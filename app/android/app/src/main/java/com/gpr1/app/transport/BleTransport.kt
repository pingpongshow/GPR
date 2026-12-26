package com.gpr1.app.transport

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.BluetoothStatusCodes
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.ParcelUuid
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import java.util.UUID

object GprBle {
    val SERVICE: UUID = UUID.fromString("4750522d-0001-4a8e-9c3d-7a1b2c3d4e5f")
    val CMD: UUID = UUID.fromString("4750522d-0002-4a8e-9c3d-7a1b2c3d4e5f")
    val EVT: UUID = UUID.fromString("4750522d-0003-4a8e-9c3d-7a1b2c3d4e5f")
    val RTCM: UUID = UUID.fromString("4750522d-0004-4a8e-9c3d-7a1b2c3d4e5f")
    val CCCD: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
    const val MTU = 247
}

data class BleDeviceItem(val address: String, val name: String, val rssi: Int)

/** Scans for advertisers of the GPR-1 service. Callers must hold the scan permission. */
@SuppressLint("MissingPermission")
class BleScanner(context: Context) {
    private val adapter = context.getSystemService(BluetoothManager::class.java)?.adapter

    private val _devices = MutableStateFlow<List<BleDeviceItem>>(emptyList())
    val devices: StateFlow<List<BleDeviceItem>> = _devices.asStateFlow()

    private val _scanning = MutableStateFlow(false)
    val scanning: StateFlow<Boolean> = _scanning.asStateFlow()

    private val _error = MutableStateFlow<String?>(null)
    val error: StateFlow<String?> = _error.asStateFlow()

    private val handler = Handler(Looper.getMainLooper())
    private val stopRunnable = Runnable { stop() }

    private val callback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val item = BleDeviceItem(
                address = result.device.address,
                name = result.scanRecord?.deviceName ?: result.device.address,
                rssi = result.rssi,
            )
            _devices.update { list -> (list.filter { it.address != item.address } + item).sortedByDescending { it.rssi } }
        }

        override fun onScanFailed(errorCode: Int) {
            _error.value = "BLE scan failed ($errorCode)"
            _scanning.value = false
        }
    }

    val isAvailable: Boolean get() = adapter != null

    fun start(durationMs: Long = 15_000) {
        val a = adapter
        if (a == null || !a.isEnabled) {
            _error.value = "Bluetooth is off or unavailable"
            return
        }
        val scanner = a.bluetoothLeScanner ?: return
        if (_scanning.value) stop()
        _devices.value = emptyList()
        _error.value = null
        val filters = listOf(ScanFilter.Builder().setServiceUuid(ParcelUuid(GprBle.SERVICE)).build())
        val settings = ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build()
        scanner.startScan(filters, settings, callback)
        _scanning.value = true
        handler.postDelayed(stopRunnable, durationMs)
    }

    fun stop() {
        handler.removeCallbacks(stopRunnable)
        if (!_scanning.value) return
        _scanning.value = false
        val a = adapter ?: return
        if (a.isEnabled) a.bluetoothLeScanner?.stopScan(callback)
    }

    fun device(address: String): BluetoothDevice? = adapter?.getRemoteDevice(address)
}

/**
 * GATT link: EVT notifications carry the frame byte stream, CMD takes frame bytes split to MTU − 3,
 * RTCM takes raw RTCM3 with write-without-response. All GATT operations go through one queue because
 * Android allows only one outstanding operation per connection.
 */
@SuppressLint("MissingPermission")
class BleTransport(
    private val context: Context,
    private val device: BluetoothDevice,
    private val sink: (ByteArray) -> Unit,
) : Transport {
    override val kind = LinkKind.BLE
    override val peer: String = device.address

    private val _state = MutableStateFlow<LinkState>(LinkState.Disconnected)
    override val state: StateFlow<LinkState> = _state.asStateFlow()

    private sealed interface Op {
        class Write(val characteristic: BluetoothGattCharacteristic, val value: ByteArray, val type: Int) : Op
        class Descriptor(val descriptor: BluetoothGattDescriptor, val value: ByteArray) : Op
    }

    private val lock = Any()
    private val queue = ArrayDeque<Op>()
    private var busy = false
    private var gatt: BluetoothGatt? = null
    private var cmdChar: BluetoothGattCharacteristic? = null
    private var rtcmChar: BluetoothGattCharacteristic? = null
    private var mtu = 23

    override fun connect() {
        if (gatt != null) return
        _state.value = LinkState.Connecting
        gatt = device.connectGatt(context, false, callback, BluetoothDevice.TRANSPORT_LE)
    }

    override fun disconnect() {
        val g = synchronized(lock) {
            queue.clear()
            busy = false
            gatt.also { gatt = null }
        }
        g?.disconnect()
        g?.close()
        _state.value = LinkState.Disconnected
    }

    override fun send(frame: ByteArray): Boolean {
        val ch = synchronized(lock) { cmdChar } ?: return false
        enqueueChunks(ch, frame, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT)
        return true
    }

    override fun sendRtcm(bytes: ByteArray) {
        val ch = synchronized(lock) { rtcmChar } ?: return
        // Corrections are only useful while fresh: drop them rather than build up a backlog.
        if (synchronized(lock) { queue.size } > MAX_QUEUED_OPS) return
        enqueueChunks(ch, bytes, BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE)
    }

    private fun enqueueChunks(ch: BluetoothGattCharacteristic, data: ByteArray, type: Int) {
        synchronized(lock) {
            val chunk = maxOf(20, mtu - 3)
            var off = 0
            while (off < data.size) {
                val n = minOf(chunk, data.size - off)
                queue.addLast(Op.Write(ch, data.copyOfRange(off, off + n), type))
                off += n
            }
        }
        pump()
    }

    private fun pump() {
        while (true) {
            val (g, op) = synchronized(lock) {
                if (busy) return
                val g = gatt ?: return
                val op = queue.removeFirstOrNull() ?: return
                busy = true
                g to op
            }
            val started = when (op) {
                is Op.Write -> writeCharacteristic(g, op)
                is Op.Descriptor -> writeDescriptor(g, op)
            }
            if (started) return
            // The stack refused the operation (e.g. its own buffer is full); drop it and continue.
            synchronized(lock) { busy = false }
        }
    }

    private fun opDone() {
        synchronized(lock) { busy = false }
        pump()
    }

    private fun writeCharacteristic(g: BluetoothGatt, op: Op.Write): Boolean =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            g.writeCharacteristic(op.characteristic, op.value, op.type) == BluetoothStatusCodes.SUCCESS
        } else {
            @Suppress("DEPRECATION")
            run {
                op.characteristic.writeType = op.type
                op.characteristic.setValue(op.value)
                g.writeCharacteristic(op.characteristic)
            }
        }

    private fun writeDescriptor(g: BluetoothGatt, op: Op.Descriptor): Boolean =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            g.writeDescriptor(op.descriptor, op.value) == BluetoothStatusCodes.SUCCESS
        } else {
            @Suppress("DEPRECATION")
            run {
                op.descriptor.setValue(op.value)
                g.writeDescriptor(op.descriptor)
            }
        }

    private fun fail(g: BluetoothGatt, reason: String) {
        val current = synchronized(lock) {
            val isCurrent = gatt === g
            if (isCurrent) {
                gatt = null
                cmdChar = null
                rtcmChar = null
                queue.clear()
                busy = false
            }
            isCurrent
        }
        g.close()
        if (current) _state.value = LinkState.Failed(reason)
    }

    private val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            when {
                status != BluetoothGatt.GATT_SUCCESS -> fail(g, "GATT error $status")
                newState == BluetoothProfile.STATE_CONNECTED -> {
                    if (!g.requestMtu(GprBle.MTU)) g.discoverServices()
                }
                newState == BluetoothProfile.STATE_DISCONNECTED -> fail(g, "Device disconnected")
            }
        }

        override fun onMtuChanged(g: BluetoothGatt, mtu: Int, status: Int) {
            if (status == BluetoothGatt.GATT_SUCCESS) synchronized(lock) { this@BleTransport.mtu = mtu }
            g.discoverServices()
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            val service = g.getService(GprBle.SERVICE)
            val cmd = service?.getCharacteristic(GprBle.CMD)
            val evt = service?.getCharacteristic(GprBle.EVT)
            val rtcm = service?.getCharacteristic(GprBle.RTCM)
            val cccd = evt?.getDescriptor(GprBle.CCCD)
            if (status != BluetoothGatt.GATT_SUCCESS || cmd == null || evt == null || cccd == null) {
                g.disconnect()
                fail(g, "GPR-1 service not found")
                return
            }
            g.setCharacteristicNotification(evt, true)
            synchronized(lock) {
                cmdChar = cmd
                rtcmChar = rtcm
                queue.addFirst(Op.Descriptor(cccd, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE))
            }
            pump()
        }

        override fun onDescriptorWrite(g: BluetoothGatt, descriptor: BluetoothGattDescriptor, status: Int) {
            if (descriptor.uuid == GprBle.CCCD) {
                if (status == BluetoothGatt.GATT_SUCCESS) {
                    _state.value = LinkState.Connected
                } else {
                    g.disconnect()
                    fail(g, "Could not enable notifications ($status)")
                    return
                }
            }
            opDone()
        }

        override fun onCharacteristicWrite(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic, status: Int) {
            opDone()
        }

        override fun onCharacteristicChanged(
            g: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            value: ByteArray,
        ) {
            if (characteristic.uuid == GprBle.EVT) sink(value)
        }

        @Deprecated("Only called on API < 33")
        override fun onCharacteristicChanged(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic) {
            @Suppress("DEPRECATION")
            val value = characteristic.value ?: return
            if (characteristic.uuid == GprBle.EVT) sink(value.copyOf())
        }
    }

    private companion object {
        const val MAX_QUEUED_OPS = 64
    }
}
