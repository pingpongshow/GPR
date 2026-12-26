package com.gpr1.app.transport

import kotlinx.coroutines.flow.StateFlow

enum class LinkKind(val label: String) { WIFI("Wi-Fi"), BLE("Bluetooth") }

sealed interface LinkState {
    data object Disconnected : LinkState
    data object Connecting : LinkState
    data object Connected : LinkState
    data class Failed(val reason: String) : LinkState
}

/**
 * A byte pipe to the gateway. Received bytes are delivered, in order, to the sink passed to the
 * implementation's constructor; they may split or join frames arbitrarily.
 */
interface Transport {
    val kind: LinkKind

    /** Human-readable peer (host name or BLE device name). */
    val peer: String
    val state: StateFlow<LinkState>

    fun connect()
    fun disconnect()

    /** Sends one complete encoded frame. Returns false when the link cannot accept it. */
    fun send(frame: ByteArray): Boolean

    /** Relays raw RTCM3 bytes to the GNSS receiver. */
    fun sendRtcm(bytes: ByteArray)
}
