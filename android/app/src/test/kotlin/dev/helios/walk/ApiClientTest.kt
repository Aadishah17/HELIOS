package dev.helios.walk

import dev.helios.walk.data.apiClient
import okhttp3.Request
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

class ApiClientTest {
    @Test fun localConnectionsAreRetiredButHostedConnectionsCanBeReused() {
        assertIdleConnections("http://10.0.2.2:8000/api/v1/", 0)
        assertIdleConnections("https://api.helios.example/api/v1/", 1)
    }

    private fun assertIdleConnections(baseUrl: String, expected: Int) {
        val client = apiClient(baseUrl)
        assertFalse(client.retryOnConnectionFailure)
        assertFalse(client.followRedirects)
        assertFalse(client.followSslRedirects)
        // Exercise both pool configurations against the same loopback HTTP/1.1 peer.
        ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).use { server ->
            server.soTimeout = 5_000
            val request = Request.Builder().url("http://127.0.0.1:${server.localPort}/").build()
            val call = client.newCall(request)
            val result = FutureTask { call.execute().use { it.code } }
            thread(isDaemon = true) { result.run() }
            try {
                server.accept().use { peer ->
                    peer.soTimeout = 5_000
                    val input = peer.getInputStream().bufferedReader()
                    while (!input.readLine().isNullOrEmpty()) { /* drain request headers */ }
                    peer.getOutputStream().write("HTTP/1.1 204 No Content\r\n\r\n".toByteArray())
                    assertEquals(204, result.get(5, TimeUnit.SECONDS))
                    assertEquals(expected, client.connectionPool.idleConnectionCount())
                }
            } finally {
                call.cancel()
                client.connectionPool.evictAll()
            }
        }
    }
}
