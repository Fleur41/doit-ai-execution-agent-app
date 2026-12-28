package com.fleur41.doit

import android.Manifest
import android.app.UiModeManager
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.BarChart
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.Checklist
import androidx.compose.material.icons.rounded.GraphicEq
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import androidx.navigation.compose.NavHost
import androidx.core.content.IntentCompat
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.fleur41.doit.alerts.SCREEN
import com.fleur41.doit.alerts.SCREENS
import com.fleur41.doit.data.User
import com.fleur41.doit.data.pageIn
import com.fleur41.doit.ui.Assistant
import com.fleur41.doit.ui.Backdrop
import com.fleur41.doit.ui.DoitTheme
import com.fleur41.doit.ui.Focus
import com.fleur41.doit.ui.Home
import com.fleur41.doit.ui.Btn
import com.fleur41.doit.ui.Kind
import com.fleur41.doit.ui.Loading
import com.fleur41.doit.ui.MeetingMinutes
import com.fleur41.doit.ui.Page
import com.fleur41.doit.ui.Palette
import com.fleur41.doit.ui.Planner
import com.fleur41.doit.ui.Progress
import com.fleur41.doit.ui.Projects
import com.fleur41.doit.ui.Search
import com.fleur41.doit.ui.Settings
import com.fleur41.doit.ui.Setup
import com.fleur41.doit.ui.SignIn
import com.fleur41.doit.ui.TaskEditor
import com.fleur41.doit.ui.Tasks
import com.fleur41.doit.ui.Theme
import com.fleur41.doit.ui.Txt
import com.fleur41.doit.ui.WeekReview
import com.fleur41.doit.ui.Welcome
import com.fleur41.doit.ui.rememberPermissions
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    private val app: AppModel by viewModels()

    override fun onStart() {
        super.onStart()
        app.visible = true
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        arrived(intent)
    }

    /** From Google, from a notification, or something that was shared from another app. */
    private fun arrived(intent: Intent) {
        googleAnswer(intent.data)?.let(app::finishGoogle)
        intent.getStringExtra(SCREEN)?.takeIf(SCREENS::contains)?.let { app.wanted.value = it }
        // Opening DOIT again from the recent apps repeats the last intent.
        if (intent.action == Intent.ACTION_SEND && intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY == 0) {
            if (intent.type == "text/plain" && intent.hasExtra(Intent.EXTRA_TEXT)) {
                val page = pageIn(intent.getStringExtra(Intent.EXTRA_TEXT).orEmpty(), intent.getStringExtra(Intent.EXTRA_SUBJECT).orEmpty())
                if (page == null) return app.notify("There is no web address in that text.")
                app.chat.page.value = page
                app.wanted.value = "assistant"
                return
            }
            val file = IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java) ?: return
            val type = intent.type.orEmpty()
            val sound = type.startsWith("audio/") || type == "application/ogg"
            if (type.startsWith("image/")) app.chat.show(file) else if (sound) app.choose(file) else app.chat.showPaper(file)
            app.wanted.value = if (sound) "meetings" else "assistant"
        }
    }

    /** The first moment of the next start, before DOIT draws anything itself, then has the right colour too. */
    private fun startWith(theme: Theme) {
        if (Build.VERSION.SDK_INT < 31) return
        getSystemService(UiModeManager::class.java).setApplicationNightMode(
            when (theme) {
                Theme.Light -> UiModeManager.MODE_NIGHT_NO
                Theme.Dark -> UiModeManager.MODE_NIGHT_YES
                Theme.Automatic -> UiModeManager.MODE_NIGHT_AUTO
            },
        )
    }

    override fun onStop() {
        app.visible = false
        super.onStop()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) arrived(intent)
        setContent {
            val saved by app.theme.collectAsStateWithLifecycle()
            val theme = saved ?: return@setContent
            DoitTheme(theme) {
                val light = Palette.light
                LaunchedEffect(light, LocalConfiguration.current.uiMode) { // Android resets the bars when this changes
                    val clear = android.graphics.Color.TRANSPARENT
                    val bars = if (light) SystemBarStyle.light(clear, clear) else SystemBarStyle.dark(clear)
                    enableEdgeToEdge(bars, bars)
                }
                LaunchedEffect(theme) { startWith(theme) }
                Box {
                    Root(app)
                    val notice by app.notice.collectAsStateWithLifecycle()
                    notice?.let { Notice(it) }
                }
            }
        }
    }
}

@Composable
private fun BoxScope.Notice(text: String) {
    val shape = RoundedCornerShape(16.dp)
    Txt(
        text, Modifier.align(Alignment.TopCenter).statusBarsPadding().padding(16.dp).fillMaxWidth().background(Palette.Raised, shape)
            .border(1.dp, Palette.Violet, shape).padding(16.dp).semantics { liveRegion = LiveRegionMode.Polite },
        weight = FontWeight.Medium,
    )
}

@Composable
private fun Root(app: AppModel) {
    val session by app.session.collectAsStateWithLifecycle()
    val busy by app.busy.collectAsStateWithLifecycle()
    when (val s = session) {
        SessionState.Loading -> Backdrop { Box(Modifier.align(Alignment.Center)) { Loading() } }
        is SessionState.Offline -> Page("You're offline") {
            Txt(s.reason, color = Palette.Muted)
            Btn("Try again", app::restore, Modifier.fillMaxWidth(), working = busy)
            Btn("Sign in to a different server", app::useAnotherServer, Modifier.fillMaxWidth(), Kind.Ghost)
        }
        SessionState.SignedOut -> {
            var creating by rememberSaveable { mutableStateOf<Boolean?>(null) }
            androidx.activity.compose.BackHandler(creating != null) { creating = null }
            when (val c = creating) {
                null -> Welcome { creating = it }
                else -> SignIn(app, c) { creating = null }
            }
        }
        is SessionState.SignedIn -> if (s.user.preferences.onboarded) SignedIn(app, s.user, busy) else Setup(app, s.user, busy)
    }
}

private val TABS = listOf(
    Triple("home", "Today", Icons.Rounded.Home),
    Triple("tasks", "Tasks", Icons.Rounded.Checklist),
    Triple("planner", "Planner", Icons.Rounded.CalendarMonth),
    Triple("progress", "Progress", Icons.Rounded.BarChart),
)

@Composable
private fun SignedIn(app: AppModel, user: User, busy: Boolean) {
    val nav = rememberNavController()
    val work by app.work.collectAsStateWithLifecycle()
    val lifecycle = LocalLifecycleOwner.current
    LaunchedEffect(lifecycle) {
        // Reload when the app comes back to the front, then once a minute while it is visible.
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                app.refresh()
                delay(60_000)
            }
        }
    }
    fun open(route: String) = nav.navigate(route) {
        launchSingleTop = true
        if (TABS.any { it.first == route }) popUpTo("home") { inclusive = route == "home" }
    }
    val back: () -> Unit = { nav.popBackStack() }
    val wanted by app.wanted.collectAsStateWithLifecycle()
    LaunchedEffect(wanted) {
        // Opening the same screen again would stop what it is doing, such as listening.
        wanted?.takeIf { it != nav.currentDestination?.route }?.let(::open)
        app.wanted.value = null
    }
    AskForNotifications(app, user)
    Box(Modifier.background(Palette.Background)) {
        NavHost(nav, "home") {
            composable("home") { Home(app, user, work, busy, ::open) }
            composable("tasks") { Tasks(app, user, busy, open = ::open) }
            composable("projects") { Projects(app, user, work, busy, back, ::open) }
            composable("project/{id}") { Tasks(app, user, busy, it.arguments?.getString("id"), back, ::open) }
            composable("planner") { Planner(app, user, work, busy) { open("focus") } }
            composable("progress") { Progress(app, work, ::open) }
            composable("assistant") { Assistant(app, user, busy, back, ::open) }
            composable("focus") { Focus(app, user, work, busy, back) }
            composable("meetings") { MeetingMinutes(app, user, busy, back) { open("assistant") } }
            composable("review") { WeekReview(app, user, busy, back) }
            composable("search") { Search(app, user, busy, back, ::open) }
            composable("settings") { Settings(app, user, busy, back) }
            composable("task?id={id}&project={project}") { TaskEditor(app, user, it.arguments?.getString("id"), it.arguments?.getString("project"), busy, back) }
        }
        val route = nav.currentBackStackEntryAsState().value?.destination?.route
        if (TABS.any { it.first == route }) BottomBar(route) { open(it) }
    }
}

@Composable
private fun BoxScope.BottomBar(route: String?, open: (String) -> Unit) = Box(
    Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(horizontal = 20.dp, vertical = 12.dp),
) {
    Row(
        Modifier.fillMaxWidth().height(68.dp).background(Palette.Bar, CircleShape).border(1.dp, Palette.Line, CircleShape).padding(horizontal = 12.dp),
        Arrangement.SpaceBetween, Alignment.CenterVertically,
    ) {
        @Composable
        fun tab(index: Int) {
            val (name, label, icon) = TABS[index]
            val on = name == route
            Box(Modifier.size(48.dp).clip(CircleShape).background(if (on) Palette.Text else Color.Transparent).selectable(on, role = Role.Tab) { open(name) }, Alignment.Center) {
                Icon(icon, label, tint = if (on) Palette.Background else Palette.Muted)
            }
        }
        tab(0)
        tab(1)
        Box(
            Modifier.offset(y = (-14).dp).shadow(22.dp, CircleShape, ambientColor = Palette.Pink, spotColor = Palette.Pink).size(70.dp).clip(CircleShape)
                .background(Palette.Accent).clickable(role = Role.Button) { open("assistant") },
            Alignment.Center,
        ) { Icon(Icons.Rounded.GraphicEq, "Talk to DOIT", Modifier.size(32.dp), Palette.OnAccent) }
        tab(2)
        tab(3)
    }
}

/** Asked once, after signing in. Later it can be changed in the phone's settings. */
@Composable
private fun AskForNotifications(app: AppModel, user: User) {
    if (Build.VERSION.SDK_INT < 33 || !user.preferences.remindersEnabled) return
    val ask = rememberPermissions(app, Manifest.permission.POST_NOTIFICATIONS) {}
    LaunchedEffect(Unit) { if (!app.phone.may(Manifest.permission.POST_NOTIFICATIONS) && app.settings.firstTimeAskingForNotifications()) ask() }
}
