package com.gpr1.app.transport

import com.gpr1.app.core.MsgType
import com.gpr1.app.core.Protocol
import com.gpr1.app.core.SeqCounter
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString

/** `ws://<host>/ws`: every binary message carries exactly one frame, in both directions. */
class WebSocketTransport(
    private val client: OkHttpClient,
    val host: String,
    private val seq: SeqCounter,
    private val sink: (ByteArray) -> Unit,
) : Transport {
    override val kind = LinkKind.WIFI
    override val peer: String get() = host

    private val _state = MutableStateFlow<LinkState>(LinkState.Disconnected)
    override val state: StateFlow<LinkState> = _state.asStateFlow()

    @Volatile
    private var socket: WebSocket? = null

    /** Callbacks from superseded sockets are ignored. */
    @Volatile
    private var active: Listener? = null

    override fun connect() {
        if (active != null) return
        _state.value = LinkState.Connecting
        val listener = Listener()
        active = listener
        socket = client.newWebSocket(Request.Builder().url("ws://$host/ws").build(), listener)
    }

    override fun disconnect() {
        active = null
        socket?.close(1000, "bye")
        socket = null
        _state.value = LinkState.Disconnected
    }

    override fun send(frame: ByteArray): Boolean = socket?.send(frame.toByteString()) ?: false

    override fun sendRtcm(bytes: ByteArray) {
        var off = 0
        while (off < bytes.size) {
            val n = minOf(Protocol.MAX_RTCM_PER_FRAME, bytes.size - off)
            send(Protocol.encode(MsgType.RTCM, bytes.copyOfRange(off, off + n), seq.next()))
            off += n
        }
    }

    private inner class Listener : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) {
            if (this !== active) return
            socket = webSocket
            _state.value = LinkState.Connected
        }

        override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
            if (this === active) sink(bytes.toByteArray())
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            end("Closed by device ($code)")
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            end(t.message ?: t.javaClass.simpleName)
        }

        private fun end(reason: String) {
            if (this !== active) return
            active = null
            socket = null
            _state.value = LinkState.Failed(reason)
        }
    }
}
