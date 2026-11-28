package com.example.joystick

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.bluetooth.*
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.VibrationEffect
import android.os.Vibrator
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebView
import java.util.concurrent.Executors
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning

@SuppressLint("MissingPermission", "SetJavaScriptEnabled")
class MainActivity : Activity() {

    private lateinit var web: WebView
    private var hid: BluetoothHidDevice? = null
    private var host: BluetoothDevice? = null
    private val exec = Executors.newSingleThreadExecutor()
    private val adapter: BluetoothAdapter? by lazy {
        (getSystemService(BLUETOOTH_SERVICE) as BluetoothManager).adapter
    }

    // Gamepad HID: 16 botões, hat, X/Y/Z/Rz (sticks), Rx/Ry (gatilhos) = 9 bytes
    private val descriptor = intArrayOf(
        0x05, 0x01, 0x09, 0x05, 0xA1, 0x01,
        0x05, 0x09, 0x19, 0x01, 0x29, 0x10, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x10, 0x81, 0x02,
        0x05, 0x01, 0x09, 0x39, 0x15, 0x01, 0x25, 0x08, 0x35, 0x00, 0x46, 0x3B, 0x01, 0x65, 0x14,
        0x75, 0x04, 0x95, 0x01, 0x81, 0x42,
        0x75, 0x04, 0x95, 0x01, 0x81, 0x03,
        0x05, 0x01, 0x09, 0x30, 0x09, 0x31, 0x09, 0x32, 0x09, 0x35,
        0x15, 0x00, 0x26, 0xFF, 0x00, 0x75, 0x08, 0x95, 0x04, 0x81, 0x02,
        0x09, 0x33, 0x09, 0x34, 0x15, 0x00, 0x26, 0xFF, 0x00, 0x75, 0x08, 0x95, 0x02, 0x81, 0x02,
        0xC0
    ).map { it.toByte() }.toByteArray()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        web = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            addJavascriptInterface(Bridge(), "Android")
            loadUrl("file:///android_asset/index.html")
        }
        setContentView(web)

        val needed = if (Build.VERSION.SDK_INT >= 31)
            arrayOf(Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_ADVERTISE)
        else emptyArray<String>()
        if (needed.any { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED })
            requestPermissions(needed, 1)
        else initHid()
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, res: IntArray) {
        if (res.isNotEmpty() && res.all { it == PackageManager.PERMISSION_GRANTED }) initHid()
    }

    private fun initHid() {
        val ad = adapter ?: return
        ad.getProfileProxy(this, object : BluetoothProfile.ServiceListener {
            override fun onServiceConnected(profile: Int, proxy: BluetoothProfile) {
                hid = proxy as BluetoothHidDevice
                registerPad()
            }
            override fun onServiceDisconnected(profile: Int) { hid = null }
        }, BluetoothProfile.HID_DEVICE)
    }

    private fun registerPad() {
        adapter?.name = "Joystick" // nome visto pelo outro dispositivo
        val sdp = BluetoothHidDeviceAppSdpSettings(
            "Joystick", "Gamepad Bluetooth", "Joystick App",
            BluetoothHidDevice.SUBCLASS2_GAMEPAD, descriptor
        )
        hid?.registerApp(sdp, null, null, exec, object : BluetoothHidDevice.Callback() {
            override fun onAppStatusChanged(pluggedDevice: BluetoothDevice?, registered: Boolean) {
                js(if (registered) "ready" else "off")
            }
            override fun onConnectionStateChanged(device: BluetoothDevice, state: Int) {
                when (state) {
                    BluetoothProfile.STATE_CONNECTED -> { host = device; js("connected", device.name) }
                    BluetoothProfile.STATE_CONNECTING -> js("connecting")
                    BluetoothProfile.STATE_DISCONNECTED -> { if (host == device) host = null; js("ready") }
                }
            }
        })
    }

    private fun js(state: String, name: String? = null) = runOnUiThread {
        val n = (name ?: "").replace("'", " ")
        web.evaluateJavascript("window.onBt&&onBt('$state','$n')", null)
    }

    inner class Bridge {
        // "mask,hat,lx,ly,rx,ry,lt,rt"
        @JavascriptInterface fun report(s: String) {
            val d = host ?: return
            val p = s.split(",").map { it.toInt() }
            val data = byteArrayOf(
                (p[0] and 0xFF).toByte(), ((p[0] shr 8) and 0xFF).toByte(), p[1].toByte(),
                p[2].toByte(), p[3].toByte(), p[4].toByte(), p[5].toByte(), p[6].toByte(), p[7].toByte()
            )
            hid?.sendReport(d, 0, data)
        }
        @JavascriptInterface fun pair() = runOnUiThread {
            startActivity(Intent(BluetoothAdapter.ACTION_REQUEST_DISCOVERABLE)
                .putExtra(BluetoothAdapter.EXTRA_DISCOVERABLE_DURATION, 300))
        }
        @JavascriptInterface fun scanQr() = runOnUiThread {
            GmsBarcodeScanning.getClient(this@MainActivity).startScan()
                .addOnSuccessListener { b ->
                    val q = (b.rawValue ?: "").replace("'", "").replace("\\", "")
                    web.evaluateJavascript("window.onQr&&onQr('$q')", null)
                }
        }
        @JavascriptInterface fun disconnect() { host?.let { hid?.disconnect(it) } }
        @JavascriptInterface fun vibrate(ms: Int) {
            val v = getSystemService(VIBRATOR_SERVICE) as Vibrator
            v.vibrate(VibrationEffect.createOneShot(ms.toLong(), VibrationEffect.DEFAULT_AMPLITUDE))
        }
    }

    override fun onDestroy() {
        hid?.unregisterApp()
        super.onDestroy()
    }
}
