package com.fleur41.doit

import android.Manifest
import android.app.PendingIntent
import android.content.ActivityNotFoundException
import android.content.BroadcastReceiver
import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.CalendarContract
import android.provider.CalendarContract.Calendars
import android.provider.CalendarContract.Events
import android.provider.CalendarContract.Instances
import android.provider.ContactsContract.CommonDataKinds
import android.telephony.PhoneNumberUtils
import android.telephony.SmsManager
import android.telephony.TelephonyManager
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.CalendarEvent
import com.fleur41.doit.data.Preview
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZoneOffset
import java.util.Locale
import java.util.concurrent.atomic.AtomicInteger

private const val CALENDAR_DAYS = 14L
private const val SENT = "com.fleur41.doit.SENT"

/** Names people use for a kind of app rather than for one app. */
private val KINDS = mapOf(
    "browser" to Intent.CATEGORY_APP_BROWSER, "internet" to Intent.CATEGORY_APP_BROWSER, "email" to Intent.CATEGORY_APP_EMAIL, "mail" to Intent.CATEGORY_APP_EMAIL,
    "maps" to Intent.CATEGORY_APP_MAPS, "music" to Intent.CATEGORY_APP_MUSIC, "gallery" to Intent.CATEGORY_APP_GALLERY, "photos" to Intent.CATEGORY_APP_GALLERY,
    "messages" to Intent.CATEGORY_APP_MESSAGING, "contacts" to Intent.CATEGORY_APP_CONTACTS, "calendar" to Intent.CATEGORY_APP_CALENDAR,
    "calculator" to Intent.CATEGORY_APP_CALCULATOR,
)

/** "whats app" finds "WhatsApp", and "maps" finds "Google Maps". An exact name wins over a part of one. */
fun bestMatch(wanted: String, names: Collection<String>): String? {
    fun String.plain() = lowercase().filter(Char::isLetterOrDigit)
    val name = wanted.plain().removeSuffix("app").ifEmpty { wanted.plain() }
    val full = wanted.plain()
    if (full.isEmpty()) return null
    val sorted = names.sortedBy { it.length }
    return sorted.find { it.plain() == full } ?: sorted.find { it.plain() == name } ?: sorted.find { it.plain().startsWith(full) }
        ?: sorted.find { n -> full.length > 2 && n.lowercase().split(' ', '-').any { it.plain() == full } }
}

/** A person's phone number or email address, from the contacts. */
data class Contact(val name: String, val address: String)

/** The phone's own calendar, contacts, text messages and email app. Contacts never leave the phone. */
class Phone(private val context: Context) {
    private val finished = context.getSharedPreferences("finished-actions", Context.MODE_PRIVATE)

    fun may(permission: String) = context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED

    val canText get() = context.packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)

    /** Actions that ran, even if telling the server failed. A second tap must not send a text twice. */
    fun hasFinished(action: String) = finished.getBoolean(action, false)

    fun setFinished(action: String) = finished.edit().putBoolean(action, true).apply()

    /** Meetings from today on, or null when the calendar is not connected. */
    suspend fun meetings(): List<CalendarEvent>? = withContext(Dispatchers.IO) {
        if (!may(Manifest.permission.READ_CALENDAR)) return@withContext null
        val zone = ZoneId.systemDefault()
        val from = LocalDate.now(zone).atStartOfDay(zone).toInstant()
        val range = Instances.CONTENT_URI.buildUpon()
        ContentUris.appendId(range, from.toEpochMilli())
        ContentUris.appendId(range, from.plus(Duration.ofDays(CALENDAR_DAYS)).toEpochMilli())
        val fields = arrayOf(Instances.TITLE, Instances.BEGIN, Instances.END, Instances.ALL_DAY, Instances.EVENT_LOCATION)
        val shown = "${Calendars.VISIBLE} = 1 AND ${Instances.SELF_ATTENDEE_STATUS} != ${CalendarContract.Attendees.ATTENDEE_STATUS_DECLINED}"
        val events = mutableListOf<CalendarEvent>()
        runCatching {
            context.contentResolver.query(range.build(), fields, shown, null, "${Instances.BEGIN} ASC")?.use { row ->
                while (row.moveToNext() && events.size < 200) {
                    val allDay = row.getInt(3) == 1
                    // All-day events are stored as midnight UTC, whatever the time zone.
                    fun time(column: Int) = Instant.ofEpochMilli(row.getLong(column)).let {
                        if (allDay) it.atZone(ZoneOffset.UTC).toLocalDate().atStartOfDay(zone).toInstant() else it
                    }
                    val title = row.getString(0).orEmpty().trim().take(200).ifEmpty { "Busy" }
                    events += CalendarEvent(title, time(1), time(2), row.getString(4).orEmpty().trim().take(200), allDay)
                }
            }
        }
        events
    }

    suspend fun numbers(name: String) = find(
        CommonDataKinds.Phone.CONTENT_FILTER_URI, name, CommonDataKinds.Phone.DISPLAY_NAME, CommonDataKinds.Phone.NUMBER,
    )

    suspend fun emails(name: String) = find(
        CommonDataKinds.Email.CONTENT_FILTER_URI, name, CommonDataKinds.Email.DISPLAY_NAME, CommonDataKinds.Email.ADDRESS,
    )

    private suspend fun find(source: Uri, name: String, nameColumn: String, addressColumn: String): List<Contact> = withContext(Dispatchers.IO) {
        if (name.isBlank() || !may(Manifest.permission.READ_CONTACTS)) return@withContext emptyList()
        val found = mutableListOf<Contact>()
        runCatching {
            context.contentResolver.query(Uri.withAppendedPath(source, Uri.encode(name)), arrayOf(nameColumn, addressColumn), null, null, null)?.use { row ->
                while (row.moveToNext()) found += Contact(row.getString(0).orEmpty(), row.getString(1).orEmpty())
            }
        }
        found.filter { it.address.isNotBlank() }.distinctBy { it.address.filterNot { c -> c.isWhitespace() || c == '-' } }.take(6)
    }

    /** Sends a text and waits until the phone reports that it went out. */
    suspend fun sendText(number: String, message: String) {
        val result = CompletableDeferred<Boolean>()
        val sms = if (Build.VERSION.SDK_INT >= 31) context.getSystemService(SmsManager::class.java) else @Suppress("DEPRECATION") SmsManager.getDefault()
        val parts = sms.divideMessage(message)
        val waiting = AtomicInteger(parts.size)
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) {
                if (resultCode != android.app.Activity.RESULT_OK) result.complete(false)
                else if (waiting.decrementAndGet() == 0) result.complete(true)
            }
        }
        if (Build.VERSION.SDK_INT >= 33) context.registerReceiver(receiver, IntentFilter(SENT), Context.RECEIVER_NOT_EXPORTED)
        else @Suppress("UnspecifiedRegisterReceiverFlag") context.registerReceiver(receiver, IntentFilter(SENT))
        try {
            val reports = parts.indices.map {
                PendingIntent.getBroadcast(context, it, Intent(SENT).setPackage(context.packageName), PendingIntent.FLAG_IMMUTABLE)
            }
            try {
                sms.sendMultipartTextMessage(number, null, parts, ArrayList(reports), null)
            } catch (_: IllegalArgumentException) {
                throw ApiException("That phone number doesn't look right.", 0)
            }
            when (withTimeoutOrNull(30_000) { result.await() }) {
                true -> Unit
                false -> throw ApiException("Your phone could not send the text. Check your signal and airtime.", 0)
                null -> throw ApiException("Your phone hasn't confirmed the text. Check your messages before you try again.", 0)
            }
        } finally {
            context.unregisterReceiver(receiver)
        }
    }

    /** For phones and tablets that cannot send texts themselves, or when the permission is refused. */
    fun openText(number: String, message: String) =
        open(Intent(Intent.ACTION_SENDTO, Uri.fromParts("smsto", number, null)).putExtra("sms_body", message), "No messaging app was found.")

    /** Apps on the phone by the name under their icon. */
    private fun apps(): Map<String, String> = context.packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
        .associate { it.loadLabel(context.packageManager).toString() to it.activityInfo.packageName }

    private fun find(app: String): String? = apps().let { it[bestMatch(app, it.keys)] }

    fun openApp(name: String) {
        val launch = find(name)?.let(context.packageManager::getLaunchIntentForPackage)
            ?: KINDS[name.trim().lowercase()]?.let { Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, it) }
            ?: throw ApiException("$name isn't on this phone.", 0)
        open(launch, "$name isn't on this phone.")
    }

    /** Opens the app with the message filled in. With a number, WhatsApp goes straight to that person; otherwise the user picks who gets it. */
    fun sendIn(app: String, number: String, message: String) {
        val target = find(app) ?: throw ApiException("$app isn't on this phone.", 0)
        val digits = if (target.startsWith("com.whatsapp")) international(number) else null
        val intent = if (digits != null) Intent(Intent.ACTION_VIEW, Uri.parse("https://wa.me/$digits?text=${Uri.encode(message)}"))
        else Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, message)
        open(intent.setPackage(target), "$app can't take a message from another app.")
    }

    /** WhatsApp needs the country code. Numbers without one belong to the SIM card's country. */
    private fun international(number: String): String? {
        if (number.isBlank()) return null
        val phone = context.getSystemService(TelephonyManager::class.java)
        val country = listOf(phone?.simCountryIso, phone?.networkCountryIso, Locale.getDefault().country).firstOrNull { !it.isNullOrBlank() }.orEmpty()
        return PhoneNumberUtils.formatNumberToE164(number, country.uppercase())?.removePrefix("+")
    }

    fun openEmail(address: String, subject: String, body: String) = open(
        Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:")).putExtra(Intent.EXTRA_EMAIL, listOf(address).filter { it.isNotBlank() }.toTypedArray())
            .putExtra(Intent.EXTRA_SUBJECT, subject).putExtra(Intent.EXTRA_TEXT, body),
        "No email app was found.",
    )

    /** Adds the meeting to the main calendar. Without one, opens the calendar app with everything filled in. */
    suspend fun addMeeting(m: Preview.Meeting) {
        val notes = listOf(m.agenda, if (m.people.isEmpty()) "" else "With: ${m.people.joinToString()}").filter { it.isNotBlank() }.joinToString("\n\n")
        val calendar = withContext(Dispatchers.IO) { mainCalendar() }
        if (calendar == null) {
            val intent = Intent(Intent.ACTION_INSERT, Events.CONTENT_URI)
                .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, m.startsAt.toEpochMilli()).putExtra(CalendarContract.EXTRA_EVENT_END_TIME, m.endsAt.toEpochMilli())
                .putExtra(Events.TITLE, m.title).putExtra(Events.DESCRIPTION, notes).putExtra(Events.EVENT_LOCATION, m.place)
            return open(intent, "No calendar app was found.")
        }
        val fields = ContentValues().apply {
            put(Events.CALENDAR_ID, calendar)
            put(Events.TITLE, m.title)
            put(Events.DESCRIPTION, notes)
            put(Events.EVENT_LOCATION, m.place)
            put(Events.DTSTART, m.startsAt.toEpochMilli())
            put(Events.DTEND, m.endsAt.toEpochMilli())
            put(Events.EVENT_TIMEZONE, ZoneId.systemDefault().id)
        }
        val added = withContext(Dispatchers.IO) { runCatching { context.contentResolver.insert(Events.CONTENT_URI, fields) }.getOrNull() }
        if (added == null) throw ApiException("Your calendar did not accept the meeting.", 0)
    }

    private fun mainCalendar(): Long? {
        if (!may(Manifest.permission.READ_CALENDAR) || !may(Manifest.permission.WRITE_CALENDAR)) return null
        val writable = "${Calendars.VISIBLE} = 1 AND ${Calendars.CALENDAR_ACCESS_LEVEL} >= ${Calendars.CAL_ACCESS_CONTRIBUTOR}"
        return runCatching {
            context.contentResolver.query(Calendars.CONTENT_URI, arrayOf(Calendars._ID), writable, null, "${Calendars.IS_PRIMARY} DESC, ${Calendars._ID} ASC")
                ?.use { if (it.moveToFirst()) it.getLong(0) else null }
        }.getOrNull()
    }

    private fun open(intent: Intent, otherwise: String) = try {
        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (_: ActivityNotFoundException) {
        throw ApiException(otherwise, 0)
    }
}
