package com.frotta.helper

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView

class MainActivity : Activity() {
    private lateinit var info: TextView
    private var auto = false
    private val perms = arrayOf(
        Manifest.permission.READ_CONTACTS,
        Manifest.permission.READ_CALL_LOG,
        Manifest.permission.READ_SMS
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        auto = intent.getBooleanExtra("auto", false)
        info = TextView(this).apply {
            textSize = 16f
            text = "Frotta Helper\nيصدّر جهات الاتصال وسجل المكالمات والرسائل لبرنامج Frotta Transfer على الكمبيوتر.\nالبيانات لا تُرسل لأي مكان؛ تُحفظ محليًا فقط."
        }
        val btn = Button(this).apply {
            text = "تصدير الآن"
            setOnClickListener { startExport() }
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 96, 48, 48)
            addView(info)
            addView(btn)
        })
        if (auto) startExport()
    }

    private fun startExport() {
        val missing = perms.filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (missing.isNotEmpty()) {
            requestPermissions(missing.toTypedArray(), 1)
            return
        }
        info.text = "جاري التصدير..."
        Thread {
            val result = Exporter.run(this)
            runOnUiThread {
                info.text = result
                if (auto) finish()
            }
        }.start()
    }

    override fun onRequestPermissionsResult(code: Int, p: Array<out String>, r: IntArray) {
        super.onRequestPermissionsResult(code, p, r)
        startExport()
    }
}
