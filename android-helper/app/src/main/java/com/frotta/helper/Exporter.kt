package com.frotta.helper

import android.content.Context
import android.net.Uri
import android.provider.CallLog
import android.provider.ContactsContract
import android.provider.Telephony
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object Exporter {
    private val fmt = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US)

    private fun esc(s: String?): String {
        val v = s ?: ""
        return "\"" + v.replace("\"", "\"\"") + "\""
    }

    private fun date(ms: Long) = fmt.format(Date(ms))

    /** يكتب الملفات في: Android/data/com.frotta.helper/files/export */
    fun run(ctx: Context): String {
        val dir = File(ctx.getExternalFilesDir(null), "export")
        dir.deleteRecursively()
        dir.mkdirs()
        val report = StringBuilder()

        fun export(name: String, header: String, block: (StringBuilder) -> Int) {
            try {
                val sb = StringBuilder("\uFEFF").append(header).append("\n")
                val n = block(sb)
                File(dir, name).writeText(sb.toString(), Charsets.UTF_8)
                report.append("$name: $n\n")
            } catch (e: Exception) {
                report.append("$name: فشل (${e.javaClass.simpleName})\n")
            }
        }

        export("contacts.csv", "الاسم,الرقم") { sb ->
            var n = 0
            ctx.contentResolver.query(
                ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                        ContactsContract.CommonDataKinds.Phone.NUMBER),
                null, null, null
            )?.use { c ->
                while (c.moveToNext()) {
                    sb.append(esc(c.getString(0))).append(',').append(esc(c.getString(1))).append('\n')
                    n++
                }
            }
            n
        }

        export("call_log.csv", "الاسم,الرقم,التاريخ,المدة (ث),النوع") { sb ->
            var n = 0
            ctx.contentResolver.query(
                CallLog.Calls.CONTENT_URI,
                arrayOf(CallLog.Calls.CACHED_NAME, CallLog.Calls.NUMBER, CallLog.Calls.DATE,
                        CallLog.Calls.DURATION, CallLog.Calls.TYPE),
                null, null, "date DESC"
            )?.use { c ->
                while (c.moveToNext()) {
                    val type = when (c.getInt(4)) {
                        1 -> "وارد"; 2 -> "صادر"; 3 -> "فائت"; 5 -> "مرفوض"; else -> c.getInt(4).toString()
                    }
                    sb.append(esc(c.getString(0))).append(',').append(esc(c.getString(1))).append(',')
                        .append(esc(date(c.getLong(2)))).append(',').append(esc(c.getString(3))).append(',')
                        .append(esc(type)).append('\n')
                    n++
                }
            }
            n
        }

        export("sms.csv", "الرقم,التاريخ,النوع,النص") { sb ->
            var n = 0
            ctx.contentResolver.query(
                Telephony.Sms.CONTENT_URI,
                arrayOf(Telephony.Sms.ADDRESS, Telephony.Sms.DATE, Telephony.Sms.TYPE, Telephony.Sms.BODY),
                null, null, "date DESC"
            )?.use { c ->
                while (c.moveToNext()) {
                    val type = if (c.getInt(2) == 1) "وارد" else "صادر"
                    sb.append(esc(c.getString(0))).append(',').append(esc(date(c.getLong(1)))).append(',')
                        .append(esc(type)).append(',').append(esc(c.getString(3))).append('\n')
                    n++
                }
            }
            n
        }

        File(dir, "done.txt").writeText(report.toString())
        return "تم التصدير:\n$report"
    }
}
