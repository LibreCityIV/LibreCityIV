package com.gta4recomp

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.StateListDrawable
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.hardware.input.InputManager
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.system.ErrnoException
import android.system.Os
import android.system.OsConstants
import android.text.TextUtils
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.Surface
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.Spinner
import android.widget.TextView
import android.window.OnBackInvokedCallback
import android.window.OnBackInvokedDispatcher
import java.io.File
import kotlin.math.abs

class MainActivity : Activity(), SurfaceHolder.Callback, InputManager.InputDeviceListener, SensorEventListener {

    companion object {
        init {
            System.loadLibrary("c++_shared")
            System.loadLibrary("openal")
            System.loadLibrary("SDL2")
            System.loadLibrary("dxvk_d3d9")
            System.loadLibrary("gta4recomp")
        }

        // Keep the original key so installed Fold8 profiles retain their controls.
        private const val PREFS_NAME = "gta4_recomp_rp6_prefs"
        private const val REQ_IMPORT_SAVE = 2003
        private const val REQ_EXPORT_SAVE = 2004
        private const val SUSPEND_GUARD_DELAY_MS = 30_000L

        private val EPISODE_TITLES = arrayOf("GTA IV", "TLAD", "TBoGT")
        private val EPISODE_SUBS = arrayOf(
            "Niko Bellic\n--episode=iv",
            "The Lost & Damned\n--episode=tlad",
            "Ballad of Gay Tony\n--episode=tbogt"
        )

        private val MICRO_HUD_LABELS = arrayOf("0: Off", "1: Compact", "2: Detailed")
    }

    // Native JNI contract (android/app/src/main/cpp/jni_bridge.cpp)
    private external fun nativeInitDriver(
        hookLibDir: String,
        internalDataDir: String
    ): String


    private external fun nativeFoldHost(total: Long, available: Long, threshold: Long, milliHz: Int): Int

    private val frameRate = FoldFrameRate()
    private var nextHostSample = 0L
    private fun sampleFoldHost(force: Boolean = false) {
        val now = SystemClock.elapsedRealtime()
        if (!force && now < nextHostSample) return
        nextHostSample = now + 2000L
        val info = android.app.ActivityManager.MemoryInfo()
        getSystemService(android.app.ActivityManager::class.java)?.getMemoryInfo(info)
        val hz = surfaceView.display?.refreshRate ?: 0f
        val presents = nativeFoldHost(info.totalMem, info.availMem, info.threshold, (hz * 1000f + 0.5f).toInt())
        if (force) {
            frameRate.reset(presents)
            return
        }
        if (Build.VERSION.SDK_INT < 30 || !resumed || !gameRunning || stoppingInProgress) return
        val surface = activeSurface ?: return
        if (!surface.isValid) return
        frameRate.sample(presents, hz) {
            try {
                surface.setFrameRate(60f, Surface.FRAME_RATE_COMPATIBILITY_DEFAULT)
                Log.i("FoldRate", "Requested 60 Hz after Present $presents (observed $hz Hz)")
                true
            } catch (e: RuntimeException) {
                Log.w("FoldRate", "Surface rejected 60 Hz after Present $presents", e)
                false
            }
        }
    }

    private external fun nativeStartGame(
        gameDir: String,
        internalDataDir: String,
        episode: Int,
        verifiedExe: ByteArray
    ): Boolean

    private external fun nativeAttachActivity()
    private external fun nativeDetachActivity()
    private external fun nativeSessionId(): Long // -1 for a superseded Activity; 0 for Idle
    private external fun nativeIsStopping(): Boolean
    private external fun nativeIvSaveUnconfirmed(): Boolean
    private external fun nativeStopGame(destroyingActivity: Boolean)
    private external fun nativeIsGameRunning(): Boolean
    private external fun nativePause(paused: Boolean)
    private external fun nativeResumeSurface(surface: Any?)
    private external fun nativeSurfaceDestroyed()
    private external fun nativeRecordSuspendMarker(session: Long, batteryPct: Int): Boolean
    private external fun nativeImportSlot(profile: String, data: ByteArray): String

    private external fun nativeUpdateUiConfig(
        userSwap: Boolean,
        gyroEnabled: Boolean,
        gyroSens: Float,
        touchShortcuts: Boolean,
        microHudMode: Int
    )

    private external fun nativeGetMicroHudStats(): String
    private external fun nativeUpdateBatteryTelemetry(voltageMv: Int, currentUa: Int, plugged: Int)
    private external fun nativeGetRuntimeStatus(): String
    private external fun nativeSetRumbleEnabled(enabled: Boolean)

    private external fun nativeOnPadButton(padIdx: Int, btnIdx: Int, down: Boolean)
    private external fun nativeOnPadMotion(
        padIdx: Int, lx: Float, ly: Float, rx: Float, ry: Float, lt: Float, rt: Float,
        l2Edge: Int, r2Edge: Int, pov: Int
    )
    private external fun nativeOnPadAxis(padIdx: Int, axisIdx: Int, value: Float)
    private external fun nativeOnPadPov(padIdx: Int, povHundredthsDeg: Int)
    private external fun nativeSetPadConnected(padIdx: Int, connected: Boolean)
    private external fun nativeOnKey(dikCode: Int, down: Boolean)
    private external fun nativeOnImuGyro(pitchRateRadS: Float, yawRateRadS: Float, rollRateRadS: Float, timestampNs: Long)

    // UI views
    private lateinit var rootFrame: FrameLayout
    private lateinit var rootLayout: LinearLayout
    private lateinit var launcherScroll: ScrollView
    private lateinit var rightPane: LinearLayout
    private lateinit var microHudView: TextView
    private lateinit var warningBanner: TextView
    private var saveUnconfirmed = false

    private lateinit var statusText: TextView
    private lateinit var byogHealthText: TextView
    private lateinit var gameDirText: TextView
    private lateinit var padStatusText: TextView

    private val episodeCards = arrayOfNulls<LinearLayout>(3)
    private val engineChecks = mutableMapOf<CheckBox, File>()
    private lateinit var microHudSpinner: Spinner
    private lateinit var swapAbxyCheck: CheckBox
    private lateinit var gyroCheck: CheckBox
    private lateinit var gyroSensSeek: SeekBar
    private lateinit var gyroSensText: TextView
    private lateinit var touchShortcutsCheck: CheckBox
    private lateinit var rumbleCheck: CheckBox

    private lateinit var importSaveButton: Button
    private lateinit var exportSaveButton: Button
    private var pendingExport: FoldSlots.Export? = null
    private lateinit var launchButton: Button
    private lateinit var stopButton: Button
    private lateinit var surfaceView: SurfaceView

    private var verifyingExe = false
    private var transferringSlot = false
    private var waitingForSurface = false
    private var resumed = false
    private var selectedEpisode = 0
    private var currentGameDir = ""
    private var gameRunning = false
    private var stoppingInProgress = false
    private var observedSession = 0L
    private var launcherOverlayVisible = true
    private val batteryWarning = FoldBattery()
    private val heldDikKeys = mutableSetOf<Int>()

    private var activeSurface: Surface? = null
    private var activeSurfaceW = 0
    private var activeSurfaceH = 0
    private var activeSurfaceFormat: Int? = null
    private var backCallback: OnBackInvokedCallback? = null
    private var inputManager: InputManager? = null
    private var sensorManager: SensorManager? = null
    private var gyroSensor: Sensor? = null

    private val mainHandler = Handler(Looper.getMainLooper())

    private fun updateWarning(failed: Boolean = nativeIvSaveUnconfirmed()) {
        saveUnconfirmed = failed
        val battery = batteryWarning.message(observedSession, ::recordSuspendMarker)
        val warning = playerWarning(battery, failed, gameRunning && !stoppingInProgress)
        warningBanner.text = warning
        warningBanner.visibility = if (warning == null) View.GONE else View.VISIBLE
    }

    private fun recordSuspendMarker(session: Long, batteryPct: Int) {
        Thread({
            if (!nativeRecordSuspendMarker(session, batteryPct)) {
                Log.w(Fold8Ce.TAG, "Suspend diagnostic unavailable")
            }
        }, "FoldSuspend").start()
    }

    private val suspendGuardRunnable = Runnable {
        if (gameRunning && !resumed) recordSuspendMarker(observedSession, -1)
    }

    private fun batteryCurrentUa(): Int = try {
        val manager = getSystemService(Context.BATTERY_SERVICE) as? BatteryManager
        manager?.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW) ?: Int.MIN_VALUE
    } catch (_: RuntimeException) {
        Int.MIN_VALUE
    }

    private val systemEventReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent == null) return
            when (intent.action) {
                Intent.ACTION_SCREEN_OFF -> pauseGuest()
                Intent.ACTION_BATTERY_CHANGED -> {
                    val level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
                    val scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
                    val plugged = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1)
                    val voltMv = intent.getIntExtra(BatteryManager.EXTRA_VOLTAGE, 0)
                    nativeUpdateBatteryTelemetry(voltMv.coerceAtLeast(0), batteryCurrentUa(), plugged)
                    batteryWarning.update(level, scale, plugged)
                    updateWarning()
                }
            }
        }
    }

    private class PadSlotState {
        var deviceId = -1
        var dpadUp = false
        var dpadRight = false
        var dpadDown = false
        var dpadLeft = false
        var hatUp = false
        var hatRight = false
        var hatDown = false
        var hatLeft = false
        var lastPov = -1
        var analogL2Down = false
        var analogR2Down = false
        var digitalL2Down = false
        var digitalR2Down = false
        var selectHeld = false
        var startHeld = false
        var l1Held = false

        fun resetState() {
            dpadUp = false; dpadRight = false; dpadDown = false; dpadLeft = false
            hatUp = false; hatRight = false; hatDown = false; hatLeft = false
            lastPov = -1
            analogL2Down = false; analogR2Down = false
            digitalL2Down = false; digitalR2Down = false
            selectHeld = false; startHeld = false; l1Held = false
        }
    }

    private val padStates = arrayOf(PadSlotState(), PadSlotState())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        check(packageName == Fold8Ce.PACKAGE || packageName == Fold8Ce.LAB_PACKAGE)
        if (packageName == Fold8Ce.LAB_PACKAGE) LabMonitor.arm(applicationContext)
        nativeAttachActivity()
        currentGameDir = detectDefaultByogDir()
        buildHandheldUi()
        loadPrefs()
        val autoLaunch = applyIntentOverrides(intent)

        inputManager = getSystemService(Context.INPUT_SERVICE) as? InputManager
        inputManager?.registerInputDeviceListener(this, null)
        sensorManager = getSystemService(Context.SENSOR_SERVICE) as? SensorManager
        gyroSensor = sensorManager?.getDefaultSensor(Sensor.TYPE_GYROSCOPE)

        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_OFF)
            addAction(Intent.ACTION_BATTERY_CHANGED)
        }
        registerReceiver(systemEventReceiver, filter)

        refreshConnectedPads()
        pushLiveUiConfig()
        nativeSetRumbleEnabled(rumbleCheck.isChecked)
        registerBackCallbackIfSupported()
        runAssetVerification()
        observeExistingSession(savedInstanceState?.getLong("launcherPausedSession") ?: 0L)

        launchButton.requestFocus()
        if (packageName == Fold8Ce.LAB_PACKAGE && intent.getBooleanExtra("foldScene", false)) {
            check(!autoLaunch && !gameRunning && savedInstanceState == null)
            launchButton.isEnabled = false
            // The same app loader and pinned Turnip as launchVerified.
            if (!runDriverInit().startsWith("TURNIP_OK:")) {
                Log.e("FoldSceneCtl", "driver unavailable")
                return
            }
            FoldScene.prepare(this)
            return
        }
        if (autoLaunch) {
            surfaceView.post {
                if (!gameRunning && !stoppingInProgress) onLaunchClicked()
            }
        }
    }

    override fun onNewIntent(intent: Intent?) {
        super.onNewIntent(intent)
        setIntent(intent)
        val autoLaunch = applyIntentOverrides(intent)
        pushLiveUiConfig()
        runAssetVerification()
        if (autoLaunch && !gameRunning && !stoppingInProgress) {
            surfaceView.post {
                if (!gameRunning && !stoppingInProgress) onLaunchClicked()
            }
        }
    }

    private fun detectDefaultByogDir(): String {
        return try {
            val external = getExternalFilesDir(null)
            Log.i(Fold8Ce.TAG, "uid=${android.os.Process.myUid()} externalFilesDir=$external")
            val game = Fold8Ce.gameDir(external)
            logFold8Storage(game.parentFile!!)
            logFold8Storage(game)
            logFold8Storage(File(game, "GTAIV.exe"))
            game.absolutePath
        } catch (e: Exception) {
            Log.e(Fold8Ce.TAG, "Cannot access app game directory", e)
            ""
        }
    }

    private fun logFold8Storage(file: File) {
        val path = file.absolutePath
        try {
            val st = Os.stat(path)
            Log.i(Fold8Ce.TAG, "stat $path uid=${st.st_uid} gid=${st.st_gid} mode=${st.st_mode.toString(8)}")
            Os.close(Os.open(path, OsConstants.O_RDONLY or OsConstants.O_CLOEXEC or OsConstants.O_NOFOLLOW, 0))
            Log.i(Fold8Ce.TAG, "open OK $path")
        } catch (e: ErrnoException) {
            Log.e(Fold8Ce.TAG, "access $path errno=${e.errno} ${e.message}")
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        if (gameRunning && launcherOverlayVisible && !stoppingInProgress)
            outState.putLong("launcherPausedSession", observedSession)
    }

    private fun pauseGuest() {
        // nativePause clears input only after the guest has entered Running.
        if (gameRunning && !launcherOverlayVisible) releaseHeldControls()
        unregisterGyroListener()
        nativePause(true)
    }

    override fun onPause() {
        resumed = false
        waitingForSurface = false
        pauseGuest()
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        if (gameRunning) {
            mainHandler.removeCallbacks(suspendGuardRunnable)
            mainHandler.postDelayed(suspendGuardRunnable, SUSPEND_GUARD_DELAY_MS)
        }
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        if (nativeSessionId() < 0L) {
            nativeAttachActivity()
            activeSurface?.takeIf { it.isValid }?.let { nativeResumeSurface(it) }
            observeExistingSession()
        }
        frameRate.reset()
        resumed = true
        refreshEngineChecks()
        resumePendingLaunch()
        mainHandler.removeCallbacks(suspendGuardRunnable)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val manualPause = gameRunning && launcherOverlayVisible && !stoppingInProgress
        nativePause(manualPause)
        refreshConnectedPads()
        if (gameRunning && !launcherOverlayVisible) {
            registerGyroListenerIfNeeded()
            setGameFullscreenMode(true)
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!gameRunning || launcherOverlayVisible || !resumed || stoppingInProgress) return
        if (hasFocus) {
            setGameFullscreenMode(true)
            registerGyroListenerIfNeeded()
        } else {
            unregisterGyroListener()
            releaseHeldControls()
        }
    }

    override fun onDestroy() {
        mainHandler.removeCallbacksAndMessages(null)
        pendingExport = null
        try { unregisterReceiver(systemEventReceiver) } catch (_: Exception) {}
        unregisterGyroListener()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            backCallback?.let { onBackInvokedDispatcher.unregisterOnBackInvokedCallback(it) }
            backCallback = null
        }
        inputManager?.unregisterInputDeviceListener(this)
        val current = nativeSessionId()
        if (current >= 0L) {
            releaseHeldControls()
            if (!isChangingConfigurations && current > 0L && current == observedSession) {
                nativeStopGame(true)
            }
            if (activeSurface != null) nativeSurfaceDestroyed()
        }
        nativeDetachActivity()
        observedSession = 0L
        gameRunning = false
        super.onDestroy()
    }

    // 200Hz IMU Gyroscope -> L2-gated nativeOnImuGyro
    private fun registerGyroListenerIfNeeded() {
        if (gyroSensor != null && ::gyroCheck.isInitialized && gyroCheck.isChecked && acceptsInput()) {
            sensorManager?.registerListener(this, gyroSensor, 5000) // 200 Hz = 5000 us
        }
    }

    private fun unregisterGyroListener() {
        sensorManager?.unregisterListener(this)
    }

    override fun onSensorChanged(event: SensorEvent?) {
        if (event == null || event.sensor.type != Sensor.TYPE_GYROSCOPE) return
        if (!gameRunning || launcherOverlayVisible || !acceptsInput()) return
        // Axis remapping for landscape handheld: pitch=X, yaw=Y, roll=Z (rad/s)
        nativeOnImuGyro(event.values[0], event.values[1], event.values[2], event.timestamp)
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    override fun onInputDeviceAdded(deviceId: Int) = refreshConnectedPads()
    override fun onInputDeviceRemoved(deviceId: Int) = refreshConnectedPads()
    override fun onInputDeviceChanged(deviceId: Int) = refreshConnectedPads()

    private fun refreshConnectedPads() {
        val prev0 = padStates[0].deviceId
        val prev1 = padStates[1].deviceId

        val padDevices = mutableListOf<InputDevice>()
        for (id in InputDevice.getDeviceIds()) {
            val dev = InputDevice.getDevice(id) ?: continue
            if (dev.isVirtual) continue
            val src = dev.sources
            val isPad = ((src and InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD) ||
                ((src and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK)
            if (isPad) padDevices.add(dev)
        }

        val internal = padDevices.firstOrNull { !it.isExternal }
        val externals = padDevices.filter { it.isExternal }
        val slot0Dev = internal ?: externals.getOrNull(0)
        val slot1Dev = if (internal != null) externals.getOrNull(0) else externals.getOrNull(1)

        val new0 = slot0Dev?.id ?: -1
        val new1 = slot1Dev?.id ?: -1
        if (prev0 != new0) {
            if (prev0 != -1) clearPadSlotInputs(0)
            padStates[0].deviceId = new0
        }
        if (prev1 != new1) {
            if (prev1 != -1) clearPadSlotInputs(1)
            padStates[1].deviceId = new1
        }

        nativeSetPadConnected(0, new0 != -1)
        nativeSetPadConnected(1, new1 != -1)

        if (::padStatusText.isInitialized) {
            val p1Name = slot0Dev?.name ?: "None"
            val p2Name = slot1Dev?.name ?: "None"
            padStatusText.text = "P1: $p1Name | P2: $p2Name"
        }
        pushLiveUiConfig()
    }

    private fun resolvePadSlot(deviceId: Int): Int {
        if (deviceId <= 0) return 0
        if (deviceId == padStates[0].deviceId) return 0
        if (deviceId == padStates[1].deviceId) return 1
        refreshConnectedPads()
        if (deviceId == padStates[1].deviceId) return 1
        return 0
    }

    // The native rumble thread owns no UI state. A queued event can outlive
    // either its Activity or the session that sent it.
    @Suppress("unused")
    fun onNativeRumble(session: Long, padIdx: Int, lowFreq: Int, highFreq: Int, durationMs: Int) {
        mainHandler.post {
            if (session > 0 && session == observedSession && session == nativeSessionId() &&
                !launcherOverlayVisible && acceptsInput() && !isDestroyed && !nativeIsStopping()) {
                deliverRumble(padIdx, lowFreq, highFreq, durationMs)
            }
        }
    }

    @Suppress("DEPRECATION")
    private fun deliverRumble(padIdx: Int, lowFreq: Int, highFreq: Int, durationMs: Int) {
        if (!::rumbleCheck.isInitialized || !rumbleCheck.isChecked) return
        val clampedMs = durationMs.coerceIn(10, 1500).toLong()
        val strength = maxOf(lowFreq, highFreq).coerceIn(0, 65535)
        if (strength <= 0) return
        val amp = ((strength * 255) / 65535).coerceIn(1, 255)

        val effect = VibrationEffect.createOneShot(clampedMs, amp)
        val targetDevId = padStates.getOrNull(padIdx)?.deviceId ?: -1

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val dev = if (targetDevId != -1) InputDevice.getDevice(targetDevId) else null
            val devVib = dev?.vibratorManager?.defaultVibrator
            if (devVib != null && devVib.hasVibrator()) {
                devVib.vibrate(effect)
                return
            }
            if (padIdx == 0) {
                val vm = getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
                val sysVib = vm?.defaultVibrator
                if (sysVib != null && sysVib.hasVibrator()) {
                    sysVib.vibrate(effect)
                }
            }
        } else if (padIdx == 0) {
            val vib = getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
            if (vib != null && vib.hasVibrator()) {
                vib.vibrate(effect)
            }
        }
    }

    private fun registerBackCallbackIfSupported() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val cb = OnBackInvokedCallback { handleBackNavigationAction() }
            backCallback = cb
            onBackInvokedDispatcher.registerOnBackInvokedCallback(
                OnBackInvokedDispatcher.PRIORITY_DEFAULT, cb
            )
        }
    }

    private fun acceptsInput() = resumed && !stoppingInProgress && hasWindowFocus()

    private fun handleBackNavigationAction() {
        if (gameRunning) setLauncherPaused(!launcherOverlayVisible) else finish()
    }

    override fun onKeyDown(keyCode: Int, event: KeyEvent?): Boolean {
        if ((!gameRunning || launcherOverlayVisible) && keyCode == KeyEvent.KEYCODE_BUTTON_START) {
            // A held SELECT+START can outlive both the overlay and Stop.
            if (event?.repeatCount == 0 && acceptsInput()) onLaunchClicked()
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val action = event.action
        val keyCode = event.keyCode
        if (keyCode == KeyEvent.KEYCODE_F10) {
            if (FoldScene.selected && action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) {
                FoldScene.close()
                return true
            }
            if (action == KeyEvent.ACTION_DOWN && event.repeatCount == 0 &&
                gameRunning && !stoppingInProgress) {
                Log.i(Fold8Ce.TAG, "F10 stop requested")
                onStopClicked()
            }
            return true
        }
        if (keyCode == KeyEvent.KEYCODE_VOLUME_UP ||
            keyCode == KeyEvent.KEYCODE_VOLUME_DOWN ||
            keyCode == KeyEvent.KEYCODE_VOLUME_MUTE) {
            return super.dispatchKeyEvent(event)
        }
        if (gameRunning && !acceptsInput()) return true

        if (!gameRunning || launcherOverlayVisible) {
            if (action == KeyEvent.ACTION_DOWN || action == KeyEvent.ACTION_UP) {
                val swap = (::swapAbxyCheck.isInitialized && swapAbxyCheck.isChecked)
                val confirmKey = if (swap) KeyEvent.KEYCODE_BUTTON_B else KeyEvent.KEYCODE_BUTTON_A
                val backKey = if (swap) KeyEvent.KEYCODE_BUTTON_A else KeyEvent.KEYCODE_BUTTON_B
                if (keyCode == backKey || keyCode == KeyEvent.KEYCODE_BACK) {
                    if (action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) handleBackNavigationAction()
                    return true
                }
                if (keyCode == confirmKey) {
                    val mapped = KeyEvent(
                        event.downTime, event.eventTime, action,
                        KeyEvent.KEYCODE_DPAD_CENTER, event.repeatCount, event.metaState,
                        event.deviceId, event.scanCode, event.flags, event.source
                    )
                    return super.dispatchKeyEvent(mapped)
                }
                if (action == KeyEvent.ACTION_DOWN && keyCode == KeyEvent.KEYCODE_BUTTON_L1) {
                    launcherScroll.pageScroll(View.FOCUS_UP)
                    return true
                }
                if (action == KeyEvent.ACTION_DOWN && keyCode == KeyEvent.KEYCODE_BUTTON_R1) {
                    launcherScroll.pageScroll(View.FOCUS_DOWN)
                    return true
                }
            }
            return super.dispatchKeyEvent(event)
        }

        if (action != KeyEvent.ACTION_DOWN && action != KeyEvent.ACTION_UP) {
            return super.dispatchKeyEvent(event)
        }
        val isDown = (action == KeyEvent.ACTION_DOWN)

        if (keyCode == KeyEvent.KEYCODE_BACK) {
            if (isDown && event.repeatCount == 0) handleBackNavigationAction()
            return true
        }

        val src = event.source
        val isGamepadSource = ((src and InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD) ||
            ((src and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK)
        val slot = resolvePadSlot(event.deviceId)
        val st = padStates[slot]

        if (isDown && event.repeatCount > 0) {
            if (mapGamepadButton(keyCode) >= 0 || (isGamepadSource && isDpadKey(keyCode)) || mapAndroidKeyToDik(keyCode) != 0) {
                return true
            }
            return super.dispatchKeyEvent(event)
        }

        val btnIdx = mapGamepadButton(keyCode)
        if (btnIdx >= 0) {
            if (keyCode == KeyEvent.KEYCODE_BUTTON_SELECT) st.selectHeld = isDown
            if (keyCode == KeyEvent.KEYCODE_BUTTON_START) st.startHeld = isDown
            if (keyCode == KeyEvent.KEYCODE_BUTTON_L1) st.l1Held = isDown

            if (slot == 0 && isDown && st.selectHeld && st.startHeld) {
                setLauncherPaused(true)
                return true
            }
            if (slot == 0 && isDown && st.selectHeld && keyCode == KeyEvent.KEYCODE_BUTTON_L1) {
                cycleMicroHudMode()
                return true
            }

            nativeOnPadButton(slot, btnIdx, isDown)
            if (keyCode == KeyEvent.KEYCODE_BUTTON_L2) {
                st.digitalL2Down = isDown
                nativeOnPadAxis(slot, 4, if (isDown) 1.0f else 0.0f)
            } else if (keyCode == KeyEvent.KEYCODE_BUTTON_R2) {
                st.digitalR2Down = isDown
                nativeOnPadAxis(slot, 5, if (isDown) 1.0f else 0.0f)
            }
            return true
        }

        if (isGamepadSource) {
            when (keyCode) {
                KeyEvent.KEYCODE_DPAD_UP -> { st.dpadUp = isDown; updateGamepadPov(slot); return true }
                KeyEvent.KEYCODE_DPAD_RIGHT -> { st.dpadRight = isDown; updateGamepadPov(slot); return true }
                KeyEvent.KEYCODE_DPAD_DOWN -> { st.dpadDown = isDown; updateGamepadPov(slot); return true }
                KeyEvent.KEYCODE_DPAD_LEFT -> { st.dpadLeft = isDown; updateGamepadPov(slot); return true }
                KeyEvent.KEYCODE_DPAD_CENTER -> { nativeOnPadButton(slot, 0, isDown); return true }
            }
        }

        val dik = mapAndroidKeyToDik(keyCode)
        if (dik != 0) {
            if (isDown) heldDikKeys.add(dik) else heldDikKeys.remove(dik)
            nativeOnKey(dik, isDown)
            return true
        }

        return super.dispatchKeyEvent(event)
    }

    override fun dispatchGenericMotionEvent(event: MotionEvent): Boolean {
        if (!gameRunning || launcherOverlayVisible) return super.dispatchGenericMotionEvent(event)
        if (!acceptsInput()) return true
        val src = event.source
        val isGamepadAxis = ((src and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK) ||
            ((src and InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD)
        if (!isGamepadAxis || event.action != MotionEvent.ACTION_MOVE) {
            return super.dispatchGenericMotionEvent(event)
        }

        val slot = resolvePadSlot(event.deviceId)
        val st = padStates[slot]

        val lx = filterNoiseFloor(event.getAxisValue(MotionEvent.AXIS_X))
        val ly = filterNoiseFloor(event.getAxisValue(MotionEvent.AXIS_Y))
        val rx = filterNoiseFloor(pickDominantAxis(event.getAxisValue(MotionEvent.AXIS_Z), event.getAxisValue(MotionEvent.AXIS_RX)))
        val ry = filterNoiseFloor(pickDominantAxis(event.getAxisValue(MotionEvent.AXIS_RZ), event.getAxisValue(MotionEvent.AXIS_RY)))

        val lTrig = maxOf(event.getAxisValue(MotionEvent.AXIS_LTRIGGER), event.getAxisValue(MotionEvent.AXIS_BRAKE)).coerceIn(0f, 1f)
        val rTrig = maxOf(event.getAxisValue(MotionEvent.AXIS_RTRIGGER), event.getAxisValue(MotionEvent.AXIS_GAS)).coerceIn(0f, 1f)

        val l2Now = if (st.analogL2Down) (lTrig > 0.15f) else (lTrig > 0.25f)
        val r2Now = if (st.analogR2Down) (rTrig > 0.15f) else (rTrig > 0.25f)
        val hx = event.getAxisValue(MotionEvent.AXIS_HAT_X)
        val hy = event.getAxisValue(MotionEvent.AXIS_HAT_Y)
        st.hatLeft = hx < -0.5f; st.hatRight = hx > 0.5f
        st.hatUp = hy < -0.5f; st.hatDown = hy > 0.5f
        // Publish this sample once. A held digital trigger owns its axis.
        st.lastPov = gamepadPov(st)
        nativeOnPadMotion(slot, lx, ly, rx, ry,
            if (st.digitalL2Down) -1f else filterNoiseFloor(lTrig),
            if (st.digitalR2Down) -1f else filterNoiseFloor(rTrig),
            triggerEdge(st.analogL2Down, l2Now), triggerEdge(st.analogR2Down, r2Now), st.lastPov)
        st.analogL2Down = l2Now
        st.analogR2Down = r2Now
        return true
    }

    private fun triggerEdge(was: Boolean, now: Boolean) =
        if (was == now) -1 else if (now) 1 else 0

    private fun mapGamepadButton(keyCode: Int): Int {
        return when (keyCode) {
            KeyEvent.KEYCODE_BUTTON_A -> 0
            KeyEvent.KEYCODE_BUTTON_B -> 1
            KeyEvent.KEYCODE_BUTTON_X -> 2
            KeyEvent.KEYCODE_BUTTON_Y -> 3
            KeyEvent.KEYCODE_BUTTON_L1 -> 4
            KeyEvent.KEYCODE_BUTTON_R1 -> 5
            KeyEvent.KEYCODE_BUTTON_SELECT -> 6
            KeyEvent.KEYCODE_BUTTON_START -> 7
            KeyEvent.KEYCODE_BUTTON_THUMBL -> 8
            KeyEvent.KEYCODE_BUTTON_THUMBR -> 9
            KeyEvent.KEYCODE_BUTTON_L2 -> 10
            KeyEvent.KEYCODE_BUTTON_R2 -> 11
            else -> -1
        }
    }

    private fun isDpadKey(keyCode: Int) =
        keyCode == KeyEvent.KEYCODE_DPAD_UP || keyCode == KeyEvent.KEYCODE_DPAD_RIGHT ||
            keyCode == KeyEvent.KEYCODE_DPAD_DOWN || keyCode == KeyEvent.KEYCODE_DPAD_LEFT ||
            keyCode == KeyEvent.KEYCODE_DPAD_CENTER

    private fun mapAndroidKeyToDik(keyCode: Int): Int = when (keyCode) {
        KeyEvent.KEYCODE_ESCAPE -> 0x01; KeyEvent.KEYCODE_1 -> 0x02; KeyEvent.KEYCODE_2 -> 0x03
        KeyEvent.KEYCODE_3 -> 0x04; KeyEvent.KEYCODE_4 -> 0x05; KeyEvent.KEYCODE_5 -> 0x06
        KeyEvent.KEYCODE_6 -> 0x07; KeyEvent.KEYCODE_7 -> 0x08; KeyEvent.KEYCODE_8 -> 0x09
        KeyEvent.KEYCODE_9 -> 0x0A; KeyEvent.KEYCODE_0 -> 0x0B; KeyEvent.KEYCODE_DEL -> 0x0E
        KeyEvent.KEYCODE_TAB -> 0x0F; KeyEvent.KEYCODE_Q -> 0x10; KeyEvent.KEYCODE_W -> 0x11
        KeyEvent.KEYCODE_E -> 0x12; KeyEvent.KEYCODE_R -> 0x13; KeyEvent.KEYCODE_T -> 0x14
        KeyEvent.KEYCODE_Y -> 0x15; KeyEvent.KEYCODE_U -> 0x16; KeyEvent.KEYCODE_I -> 0x17
        KeyEvent.KEYCODE_O -> 0x18; KeyEvent.KEYCODE_P -> 0x19; KeyEvent.KEYCODE_ENTER -> 0x1C
        KeyEvent.KEYCODE_CTRL_LEFT -> 0x1D; KeyEvent.KEYCODE_A -> 0x1E; KeyEvent.KEYCODE_S -> 0x1F
        KeyEvent.KEYCODE_D -> 0x20; KeyEvent.KEYCODE_F -> 0x21; KeyEvent.KEYCODE_G -> 0x22
        KeyEvent.KEYCODE_H -> 0x23; KeyEvent.KEYCODE_J -> 0x24; KeyEvent.KEYCODE_K -> 0x25
        KeyEvent.KEYCODE_L -> 0x26; KeyEvent.KEYCODE_SHIFT_LEFT -> 0x2A; KeyEvent.KEYCODE_Z -> 0x2C
        KeyEvent.KEYCODE_X -> 0x2D; KeyEvent.KEYCODE_C -> 0x2E; KeyEvent.KEYCODE_V -> 0x2F
        KeyEvent.KEYCODE_B -> 0x30; KeyEvent.KEYCODE_N -> 0x31; KeyEvent.KEYCODE_M -> 0x32
        KeyEvent.KEYCODE_ALT_LEFT -> 0x38; KeyEvent.KEYCODE_SPACE -> 0x39
        KeyEvent.KEYCODE_DPAD_UP -> 0xC8; KeyEvent.KEYCODE_DPAD_LEFT -> 0xCB
        KeyEvent.KEYCODE_DPAD_RIGHT -> 0xCD; KeyEvent.KEYCODE_DPAD_DOWN -> 0xD0
        else -> 0
    }

    private fun pickDominantAxis(primary: Float, secondary: Float) =
        if (abs(primary) >= abs(secondary)) primary else secondary

    private fun filterNoiseFloor(raw: Float) =
        if (abs(raw) < 0.03f) 0.0f else raw.coerceIn(-1.0f, 1.0f)

    private fun gamepadPov(st: PadSlotState): Int {
        val up = st.dpadUp || st.hatUp
        val right = st.dpadRight || st.hatRight
        val down = st.dpadDown || st.hatDown
        val left = st.dpadLeft || st.hatLeft
        return when {
            up && right -> 4500; down && right -> 13500; down && left -> 22500; up && left -> 31500
            up -> 0; right -> 9000; down -> 18000; left -> 27000; else -> -1
        }
    }

    private fun updateGamepadPov(slot: Int) {
        val st = padStates[slot]
        val pov = gamepadPov(st)
        if (pov != st.lastPov) {
            st.lastPov = pov
            nativeOnPadPov(slot, pov)
        }
    }

    private fun clearPadSlotInputs(slot: Int) {
        // Even a zero button or axis sample marks a pad as connected.
        if (padStates[slot].deviceId == -1) {
            nativeSetPadConnected(slot, false)
        } else {
            for (b in 0..9) nativeOnPadButton(slot, b, false)
            nativeOnPadMotion(slot, 0f, 0f, 0f, 0f, 0f, 0f, 0, 0, -1)
        }
        padStates[slot].resetState()
    }

    private fun releaseHeldControls() {
        clearPadSlotInputs(0)
        clearPadSlotInputs(1)
        for (dik in heldDikKeys.toList()) nativeOnKey(dik, false)
        heldDikKeys.clear()
    }

    private fun cycleMicroHudMode() {
        val next = (microHudSpinner.selectedItemPosition + 1) % 3
        microHudSpinner.setSelection(next)
        pushLiveUiConfig()
        persistPrefs()
        updateMicroHudVisibility()
    }

    private fun updateMicroHudVisibility() {
        if (!::microHudView.isInitialized) return
        val mode = microHudSpinner.selectedItemPosition
        microHudView.visibility = if (gameRunning && !launcherOverlayVisible && mode > 0) View.VISIBLE else View.GONE
    }

    private fun sampleMicroHud() {
        // -1/-1 updates only the current. Voltage and charge state
        // come from the last ACTION_BATTERY_CHANGED broadcast.
        nativeUpdateBatteryTelemetry(-1, batteryCurrentUa(), -1)
        sampleFoldHost()
        if (::microHudView.isInitialized && microHudView.visibility == View.VISIBLE) {
            val cols = nativeGetMicroHudStats().split('\t')
            val fps = cols.getOrNull(0) ?: "0.0"
            val p99 = cols.getOrNull(1) ?: "0.0"
            val power = cols.getOrNull(2)?.takeUnless { it == "NA" }?.let { "${it}W" } ?: "—"
            val cpu7 = cols.getOrNull(3) ?: "0"
            val mem = cols.getOrNull(4) ?: "0"
            val prime = cols.getOrNull(5) ?: "0.0"
            val pending = cols.getOrNull(7)?.toLongOrNull() ?: 0L
            val timing = if (pending >= 500) "Present gap ${pending}ms"
                         else "$fps Present/s | ${p99}ms P99"
            val mode = microHudSpinner.selectedItemPosition
            microHudView.text = if (mode >= 2) {
                "$timing | $power | CPU7 ${cpu7}MHz (${prime}%) | ${mem} MiB"
            } else {
                "$timing | $power"
            }
        }
    }

    private fun setLauncherPaused(paused: Boolean) {
        if (paused == launcherOverlayVisible || !acceptsInput() ||
            nativeSessionId() != observedSession || nativeIsStopping()) return
        if (paused) pauseGuest()
        launcherOverlayVisible = paused
        setGameFullscreenMode(!paused)
        if (paused) {
            statusText.text = "Paused (B / BACK to resume) — ${nativeGetRuntimeStatus()}"
        } else {
            nativePause(false)
            registerGyroListenerIfNeeded()
        }
    }

    @Suppress("DEPRECATION")
    private fun setGameFullscreenMode(fullscreen: Boolean) {
        if (fullscreen) {
            launcherScroll.visibility = View.GONE
            launchButton.visibility = View.GONE
            stopButton.visibility = View.GONE
            rootLayout.fitsSystemWindows = false
            rootLayout.setPadding(0, 0, 0, 0)
            rightPane.setPadding(0, 0, 0, 0)
            (surfaceView.layoutParams as LinearLayout.LayoutParams).bottomMargin = 0
            surfaceView.requestLayout()

            val lp = window.attributes
            lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            window.attributes = lp

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                window.insetsController?.let { c ->
                    c.hide(WindowInsets.Type.statusBars() or WindowInsets.Type.navigationBars())
                    c.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                }
            } else {
                window.decorView.systemUiVisibility = (
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or
                        View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
                        View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    )
            }
            applyEdgeGestureExclusion(true)
        } else {
            applyEdgeGestureExclusion(false)
            launcherScroll.visibility = View.VISIBLE
            launchButton.visibility = View.VISIBLE
            stopButton.visibility = if (gameRunning) View.VISIBLE else View.GONE
            launchButton.text = if (gameRunning) "RESUME GAME  [BACK / B]" else "LAUNCH GAME  [START]"
            rootLayout.fitsSystemWindows = true
            rootLayout.setPadding(dp(16), dp(12), dp(16), dp(12))
            rightPane.setPadding(dp(12), 0, 0, 0)
            (surfaceView.layoutParams as LinearLayout.LayoutParams).bottomMargin = dp(12)
            surfaceView.requestLayout()

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                window.insetsController?.show(WindowInsets.Type.statusBars() or WindowInsets.Type.navigationBars())
            } else {
                window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_VISIBLE
            }
            updateActionButtonsEnabled()
            launchButton.requestFocus()
        }
        updateMicroHudVisibility()
    }

    private fun applyEdgeGestureExclusion(enable: Boolean) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return
        rootLayout.post {
            if (!enable) {
                rootLayout.systemGestureExclusionRects = emptyList()
                return@post
            }
            val w = rootLayout.width
            val h = rootLayout.height
            if (w <= 0 || h <= 0) return@post
            val stripW = dp(32)
            val maxStripH = dp(190).coerceAtMost(h)
            val top = ((h - maxStripH) / 2).coerceAtLeast(0)
            val bottom = (top + maxStripH).coerceAtMost(h)
            rootLayout.systemGestureExclusionRects = listOf(
                Rect(0, top, stripW, bottom),
                Rect((w - stripW).coerceAtLeast(0), top, w, bottom)
            )
        }
    }

    override fun surfaceCreated(holder: SurfaceHolder) {
        sampleFoldHost(true)
        activeSurface = holder.surface
        activeSurfaceW = holder.surfaceFrame.width()
        activeSurfaceH = holder.surfaceFrame.height()
        activeSurfaceFormat = null
        nativeResumeSurface(holder.surface)
        resumePendingLaunch()
    }

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {
        val sameFormat = activeSurfaceFormat == null || format == activeSurfaceFormat
        activeSurfaceFormat = format
        if (sameFormat && holder.surface === activeSurface &&
            width == activeSurfaceW && height == activeSurfaceH) return
        frameRate.reset()
        activeSurface = holder.surface
        activeSurfaceW = width; activeSurfaceH = height
        nativeResumeSurface(holder.surface)
    }

    override fun surfaceDestroyed(holder: SurfaceHolder) {
        activeSurface = null
        activeSurfaceW = 0
        activeSurfaceH = 0
        activeSurfaceFormat = null
        nativeSurfaceDestroyed()
    }

    private fun buildHandheldUi() {
        rootFrame = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#0B0E14"))
        }

        rootLayout = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            fitsSystemWindows = true
            setBackgroundColor(Color.parseColor("#0B0E14"))
            setPadding(dp(16), dp(12), dp(16), dp(12))
        }

        val launchId = View.generateViewId()

        launcherScroll = ScrollView(this).apply {
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1.4f)
            isFillViewport = true
        }
        val form = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, 0, dp(12), dp(12))
        }

        form.addView(TextView(this).apply {
            text = "LibreCity IV · Complete Edition"
            setTextColor(Color.WHITE)
            textSize = 18f
            typeface = Typeface.DEFAULT_BOLD
        })
        padStatusText = TextView(this).apply {
            text = "P1: None | P2: None"
            setTextColor(Color.parseColor("#B0BEC5"))
            textSize = 12f
            setPadding(0, dp(2), 0, dp(2))
        }
        form.addView(padStatusText)

        statusText = TextView(this).apply {
            text = "Ready (D-Pad/L1/R1 navigate, A select, START launch)"
            setTextColor(Color.parseColor("#4FC3F7"))
            textSize = 12f
            setPadding(0, dp(2), 0, dp(6))
        }
        form.addView(statusText)

        // --- 1. Trilogy Episode Selector Cards ---
        form.addView(makeSectionHeader("1. Episode Selector (GTA IV / TLAD / TBoGT)"))
        val epRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, dp(2), 0, dp(6))
        }
        for (idx in 0..2) {
            val card = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                isFocusable = true
                isClickable = true
                setPadding(dp(8), dp(10), dp(8), dp(10))
                setOnClickListener {
                    selectEpisode(idx)
                    persistPrefs()
                }
                addView(TextView(this@MainActivity).apply {
                    text = EPISODE_TITLES[idx]
                    setTextColor(Color.WHITE)
                    textSize = 15f
                    typeface = Typeface.DEFAULT_BOLD
                    gravity = Gravity.CENTER
                })
                addView(TextView(this@MainActivity).apply {
                    text = EPISODE_SUBS[idx]
                    setTextColor(Color.parseColor("#90A4AE"))
                    textSize = 10f
                    gravity = Gravity.CENTER
                    setPadding(0, dp(2), 0, 0)
                })
            }
            episodeCards[idx] = card
            epRow.addView(card, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                if (idx < 2) marginEnd = dp(6)
            })
        }
        form.addView(epRow)
        refreshEpisodeCardStyles()

        form.addView(makeSectionHeader("2. 2040 × 1540 · 30 FPS · Mesa Turnip 27"))
        form.addView(TextView(this).apply {
            text = "Engine features · GTA IV only · Applied at launch"
            setTextColor(Color.parseColor("#CFD8DC"))
            textSize = 12f
        })
        form.addView(LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(makeEngineCheck("Local rain gusts", "iv-rain-gusts"),
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(makeEngineCheck("Footstep ripples in puddles", "iv-contact-ripples"),
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.3f))
        })
        form.addView(makeSectionHeader("3. Controls & display"))
        microHudSpinner = makeSpinner(MICRO_HUD_LABELS).apply {
            onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
                override fun onItemSelected(p: AdapterView<*>?, v: View?, pos: Int, id: Long) { pushLiveUiConfig() }
                override fun onNothingSelected(p: AdapterView<*>?) {}
            }
        }
        form.addView(makeLabeledRow("Micro-HUD (SELECT+L1)", microHudSpinner))

        swapAbxyCheck = makeCheckBox("Swap ABXY", false).apply {
            setOnCheckedChangeListener { _, _ -> pushLiveUiConfig() }
        }
        gyroCheck = makeCheckBox("L2 > 0.25 Gyroscope Fine-Aiming (200 Hz IMU)", true).apply {
            setOnCheckedChangeListener { _, _ -> pushLiveUiConfig() }
        }
        touchShortcutsCheck = makeCheckBox("Tap HUD Shortcuts (Radar Map / Phone / Radio)", true).apply {
            setOnCheckedChangeListener { _, _ -> pushLiveUiConfig() }
        }
        rumbleCheck = makeCheckBox("Controller vibration", true).apply {
            setOnCheckedChangeListener { _, checked -> nativeSetRumbleEnabled(checked) }
        }
        form.addView(swapAbxyCheck)
        form.addView(gyroCheck)

        gyroSensText = TextView(this).apply {
            text = "1.0x"
            setTextColor(Color.WHITE)
            textSize = 12f
        }
        gyroSensSeek = SeekBar(this).apply {
            max = 12 // 0.6x .. 1.8x
            progress = 4
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(sb: SeekBar?, prog: Int, fromUser: Boolean) {
                    val sens = 0.6f + prog * 0.1f
                    gyroSensText.text = String.format("%.1fx", sens)
                    pushLiveUiConfig()
                }
                override fun onStartTrackingTouch(sb: SeekBar?) {}
                override fun onStopTrackingTouch(sb: SeekBar?) {}
            })
        }
        form.addView(LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(TextView(this@MainActivity).apply {
                text = "Gyro Aim Sensitivity"
                setTextColor(Color.parseColor("#CFD8DC"))
                textSize = 12f
            }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(gyroSensSeek, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.1f))
            addView(gyroSensText, LinearLayout.LayoutParams(dp(42), ViewGroup.LayoutParams.WRAP_CONTENT))
        })
        form.addView(touchShortcutsCheck)
        form.addView(rumbleCheck)

        form.addView(makeSectionHeader("4. Local game & saves"))
        gameDirText = TextView(this).apply {
            text = currentGameDir
            setTextColor(Color.WHITE)
            textSize = 12f
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.MIDDLE
            isFocusable = true
            isClickable = true
            background = makeFocusableCardBg("#141923")
            setPadding(dp(10), dp(8), dp(10), dp(8))
        }
        form.addView(gameDirText)
        byogHealthText = TextView(this).apply {
            text = "Health: pending verification"
            setTextColor(Color.parseColor("#A5D6A7"))
            textSize = 11f
            setPadding(0, dp(4), 0, dp(4))
        }
        form.addView(byogHealthText)

        val dirRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        dirRow.addView(makeButton("Verify BYOG") { persistPrefs(); runAssetVerification() },
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        form.addView(dirRow)

        val saveRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, dp(6), 0, dp(8))
        }
        importSaveButton = makeButton("Import IV to SGTA400") { launchImportSavePicker() }
        exportSaveButton = makeButton("Export Save") { launchExportSavePicker() }
        saveRow.addView(importSaveButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { marginEnd = dp(6) })
        saveRow.addView(exportSaveButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        form.addView(saveRow)

        launcherScroll.addView(form)
        rootLayout.addView(launcherScroll)

        // Right pane: SurfaceView + Launch / Stop
        rightPane = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 0.9f)
            setPadding(dp(12), 0, 0, 0)
        }
        surfaceView = SurfaceView(this).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f).apply {
                bottomMargin = dp(12)
            }
            isFocusable = false
            holder.setFormat(PixelFormat.RGBX_8888)
            val (fixedW, fixedH) = 2040 to 1540
            holder.setFixedSize(fixedW, fixedH)
            holder.addCallback(this@MainActivity)
        }
        rightPane.addView(surfaceView)

        launchButton = makeButton("LAUNCH GAME  [START]") { onLaunchClicked() }.apply {
            id = launchId
            textSize = 15f
            setPadding(dp(14), dp(12), dp(14), dp(12))
        }
        rightPane.addView(launchButton, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(8) })

        stopButton = makeButton("Stop Game") { onStopClicked() }.apply { visibility = View.GONE }
        rightPane.addView(stopButton, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ))

        rootLayout.addView(rightPane)
        rootFrame.addView(rootLayout, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ))

        // Top non-occluding Micro-HUD overlay (SELECT + L1 toggleable)
        microHudView = TextView(this).apply {
            visibility = View.GONE
            text = "— FPS"
            setTextColor(Color.WHITE)
            typeface = Typeface.MONOSPACE
            textSize = 11f
            setPadding(dp(8), dp(2), dp(8), dp(2))
            background = GradientDrawable().apply {
                setColor(Color.argb(180, 11, 14, 20))
                cornerRadius = dp(6).toFloat()
            }
        }
        rootFrame.addView(microHudView, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
            Gravity.TOP or Gravity.CENTER_HORIZONTAL
        ).apply { topMargin = dp(4) })

        // The player can still use the save menu while the banner is visible.
        warningBanner = TextView(this).apply {
            visibility = View.GONE
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            textSize = 12f
            typeface = Typeface.DEFAULT_BOLD
            setPadding(dp(12), dp(4), dp(12), dp(4))
            setBackgroundColor(Color.argb(220, 183, 28, 28))
        }
        rootFrame.addView(warningBanner, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
            Gravity.TOP or Gravity.CENTER_HORIZONTAL
        ).apply { topMargin = dp(28) })

        setContentView(rootFrame)
    }

    private fun selectEpisode(idx: Int) {
        selectedEpisode = idx.coerceIn(0, 2)
        refreshEpisodeCardStyles()
        refreshEngineChecks()
        if (::byogHealthText.isInitialized && !gameRunning) runAssetVerification()
    }

    private fun canEditEngineFeatures() = selectedEpisode == 0 && launcherOverlayVisible &&
        !verifyingExe && !gameRunning && !stoppingInProgress && !nativeIsGameRunning()

    private fun engineFlagSet(file: File): Boolean {
        val info = try {
            Os.lstat(file.absolutePath)
        } catch (e: ErrnoException) {
            if (e.errno == OsConstants.ENOENT) return false
            throw e
        }
        // Never replace or delete an unexpected file in the app directory.
        check(OsConstants.S_ISREG(info.st_mode) && info.st_size == 0L &&
            info.st_nlink == 1L && info.st_uid == android.os.Process.myUid())
        return true
    }

    private fun makeEngineCheck(label: String, name: String): CheckBox {
        val file = File(filesDir, name)
        return makeCheckBox(label, false).apply {
            engineChecks[this] = file
            setOnClickListener {
                if (canEditEngineFeatures()) {
                    try {
                        if (isChecked != engineFlagSet(file)) {
                            check(if (isChecked) file.createNewFile() else file.delete())
                        }
                    } catch (e: Exception) {
                        Log.e(Fold8Ce.TAG, "Cannot save engine setting $name", e)
                        statusText.text = "Could not save engine setting. Please try again."
                    }
                }
                refreshEngineChecks()
            }
        }
    }

    private fun refreshEngineChecks() {
        val editable = canEditEngineFeatures()
        for ((box, file) in engineChecks) {
            try {
                box.isChecked = selectedEpisode == 0 && engineFlagSet(file)
                box.isEnabled = editable
            } catch (e: Exception) {
                Log.e(Fold8Ce.TAG, "Cannot read engine setting ${file.name}", e)
                box.isChecked = false
                box.isEnabled = false
                statusText.text = "Engine setting unavailable."
            }
            box.alpha = if (box.isEnabled) 1f else 0.55f
        }
    }

    private fun refreshEpisodeCardStyles() {
        for (i in 0..2) {
            val card = episodeCards[i] ?: continue
            val selected = (i == selectedEpisode)
            val normal = GradientDrawable().apply {
                setColor(Color.parseColor(if (selected) "#1C293D" else "#141923"))
                cornerRadius = dp(8).toFloat()
                setStroke(dp(if (selected) 2 else 1), Color.parseColor(if (selected) "#4FC3F7" else "#263244"))
            }
            val focused = GradientDrawable().apply {
                setColor(Color.parseColor("#24354E"))
                cornerRadius = dp(8).toFloat()
                setStroke(dp(2), Color.parseColor("#4FC3F7"))
            }
            card.background = StateListDrawable().apply {
                addState(intArrayOf(android.R.attr.state_focused), focused)
                addState(intArrayOf(), normal)
            }
        }
    }

    private fun pushLiveUiConfig() {
        if (!::gyroSensSeek.isInitialized) return
        val gyroSens = 0.6f + gyroSensSeek.progress * 0.1f
        nativeUpdateUiConfig(
            swapAbxyCheck.isChecked,
            gyroCheck.isChecked,
            gyroSens,
            touchShortcutsCheck.isChecked,
            microHudSpinner.selectedItemPosition
        )
        updateMicroHudVisibility()
    }

    private fun runDriverInit(): String {
        if (gameRunning || stoppingInProgress || nativeIsGameRunning()) {
            val msg = "DRIVER_ERR: Cannot re-init Vulkan driver while game is running"
            statusText.text = msg
            return msg
        }
        val res = nativeInitDriver(
            applicationInfo.nativeLibraryDir,
            filesDir.absolutePath
        )
        statusText.text = res
        return res
    }

    private fun runAssetVerification(): String {
        val dir = currentGameDir
        val res = when {
            dir.isEmpty() -> "MISSING: App storage unavailable"
            else -> Fold8Ce.checkAssets(File(dir), selectedEpisode)
        }
        if (!res.startsWith("OK:")) Log.e(Fold8Ce.TAG, res)
        byogHealthText.text = "Health: $res"
        byogHealthText.setTextColor(
            if (res.startsWith("OK:")) Color.parseColor("#A5D6A7") else Color.parseColor("#EF5350")
        )
        statusText.text = res
        return res
    }

    private fun resumePendingLaunch() {
        if (waitingForSurface && resumed && activeSurface?.isValid == true) {
            waitingForSurface = false
            surfaceView.post { onLaunchClicked() }
        }
    }

    private fun onLaunchClicked() {
        if (FoldScene.selected) return
        if (verifyingExe || transferringSlot || isFinishing || isDestroyed || nativeSessionId() < 0L) return
        if (stoppingInProgress || (!gameRunning && nativeIsGameRunning())) {
            statusText.text = "Please wait: previous session is stopping..."
            return
        }
        if (gameRunning) {
            persistPrefs()
            pushLiveUiConfig()
            setLauncherPaused(false)
            return
        }
        if (!resumed || activeSurface?.isValid != true) {
            waitingForSurface = true
            statusText.text = "Waiting for display…"
            return
        }
        persistPrefs()
        val assetCheck = runAssetVerification()
        if (!assetCheck.startsWith("OK:")) return

        verifyingExe = true
        updateActionButtonsEnabled()
        statusText.text = "Checking GTAIV.exe SHA-256…"
        Thread({
            val result = runCatching { Fold8Ce.verifiedExe(getExternalFilesDir(null)) }
            mainHandler.post {
                if (isFinishing || isDestroyed) return@post
                verifyingExe = false
                updateActionButtonsEnabled()
                if (nativeSessionId() != 0L) return@post
                if (!resumed || activeSurface?.isValid != true) {
                    statusText.text = "Launch cancelled. Return to the game and retry."
                    return@post
                }
                val bytes = result.getOrElse {
                    Log.e(Fold8Ce.TAG, "CE verification failed", it)
                    statusText.text = "Cannot launch: ${it.message}"
                    return@post
                }
                Log.i(Fold8Ce.TAG, "Verified GTAIV.exe SHA-256=${Fold8Ce.SHA256}")
                launchVerified(bytes)
            }
        }, "Fold8Verify").start()
    }

    private fun launchVerified(verifiedExe: ByteArray) {
        val drvResult = runDriverInit()
        if (drvResult.startsWith("DRIVER_ERR:")) return
        if (!drvResult.startsWith("TURNIP_OK:")) {
            statusText.text = "Fold8 requires Mesa Turnip"
            return
        }

        pushLiveUiConfig()
        launcherOverlayVisible = false
        releaseHeldControls()
        setGameFullscreenMode(true)
        surfaceView.post {
            if (!resumed || transferringSlot || isFinishing || isDestroyed || nativeSessionId() != 0L ||
                activeSurface?.isValid != true) {
                launcherOverlayVisible = true
                setGameFullscreenMode(false)
                return@post
            }
            sampleFoldHost(true)
            val started = nativeStartGame(
                currentGameDir,
                filesDir.absolutePath,
                selectedEpisode,
                verifiedExe
            )
            if (started) {
                frameRate.reset(0)
                observedSession = nativeSessionId()
                gameRunning = true
                updateWarning()
                updateActionButtonsEnabled()
                refreshConnectedPads()
                registerGyroListenerIfNeeded()
                updateMicroHudVisibility()
                statusText.text = "Launched (${EPISODE_TITLES[selectedEpisode]}) — $drvResult"
                pollGameLifecycle(observedSession)
            } else {
                launcherOverlayVisible = true
                setGameFullscreenMode(false)
                statusText.text = "Failed to start — ${nativeGetRuntimeStatus()}"
            }
        }
    }

    private fun observeExistingSession(pausedSession: Long = if (launcherOverlayVisible) observedSession else 0L) {
        val id = nativeSessionId()
        if (id < 0L) return
        observedSession = id
        gameRunning = id != 0L
        stoppingInProgress = gameRunning && nativeIsStopping()
        updateWarning()
        launcherOverlayVisible = !gameRunning || stoppingInProgress || id == pausedSession
        updateActionButtonsEnabled()
        if (gameRunning) {
            statusText.text = nativeGetRuntimeStatus()
            setGameFullscreenMode(!launcherOverlayVisible)
            pollGameLifecycle(id)
        }
    }

    private fun pollGameLifecycle(id: Long) {
        if (isDestroyed || !gameRunning || observedSession != id) return
        val current = nativeSessionId()
        if (current < 0L) return
        if (current == 0L) {
            val status = nativeGetRuntimeStatus()
            if (stoppingInProgress) Log.i(Fold8Ce.TAG, "STOP_COMPLETE $status")
            statusText.text = if (stoppingInProgress) "Stopped — $status" else "Exited — $status"
            gameRunning = false
            stoppingInProgress = false
            observedSession = 0L
            updateWarning()
            launcherOverlayVisible = true
            unregisterGyroListener()
            releaseHeldControls()
            updateActionButtonsEnabled()
            setGameFullscreenMode(false)
            return
        }
        if (current != id) return
        val failed = nativeIvSaveUnconfirmed()
        if (failed != saveUnconfirmed) updateWarning(failed)
        if (nativeIsStopping()) {
            stoppingInProgress = true
            updateActionButtonsEnabled()
            statusText.text = nativeGetRuntimeStatus()
        }
        if (resumed && !launcherOverlayVisible && !stoppingInProgress) sampleMicroHud()
        mainHandler.postDelayed({ pollGameLifecycle(id) }, if (stoppingInProgress) 100L else 500L)
    }

    private fun onStopClicked() {
        if (!gameRunning || stoppingInProgress || nativeSessionId() != observedSession) return
        stoppingInProgress = true
        nativeStopGame(false)
        releaseHeldControls()
        unregisterGyroListener()
        updateActionButtonsEnabled()
        launchButton.text = "STOPPING..."
    }

    private fun updateActionButtonsEnabled() {
        val idle = !verifyingExe && !transferringSlot && !gameRunning && !stoppingInProgress
        refreshEngineChecks()
        importSaveButton.isEnabled = idle
        exportSaveButton.isEnabled = idle
        launchButton.isEnabled = !verifyingExe && !transferringSlot && !stoppingInProgress
        stopButton.isEnabled = !stoppingInProgress
    }

    @Suppress("DEPRECATION")
    private fun launchImportSavePicker() {
        if (gameRunning || stoppingInProgress) {
            statusText.text = "Stop the game before importing save files"
            return
        }
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
        }, REQ_IMPORT_SAVE)
    }

    private fun <T> slotTask(message: String, work: () -> T, done: (T) -> Unit) {
        if (gameRunning || stoppingInProgress || verifyingExe || transferringSlot || nativeSessionId() != 0L) {
            statusText.text = "Slot transfer cancelled. Stop the game and retry."
            return
        }
        transferringSlot = true
        updateActionButtonsEnabled()
        statusText.text = message
        Thread({
            val result = runCatching(work)
            mainHandler.post {
                transferringSlot = false
                if (!isFinishing && !isDestroyed && nativeSessionId() == 0L) {
                    updateActionButtonsEnabled()
                    result.onSuccess(done).onFailure { statusText.text = "Slot transfer failed. Try again." }
                }
            }
        }, "FoldSlot").start()
    }

    @Suppress("DEPRECATION")
    private fun launchExportSavePicker() {
        slotTask("Reading latest slot…", { FoldSlots.latest(getInternalSaveDir()) }) { latest ->
            pendingExport = latest
            if (latest == null) {
                statusText.text = "No readable SGTA4NN slot found to export"
                return@slotTask
            }
            startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "application/octet-stream"
                putExtra(Intent.EXTRA_TITLE, latest.name)
            }, REQ_EXPORT_SAVE)
        }
    }

    @Suppress("DEPRECATION")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        val selected = if (requestCode == REQ_EXPORT_SAVE) pendingExport.also { pendingExport = null } else null
        if (resultCode != RESULT_OK || data == null) return
        val uri = data.data ?: return
        if (requestCode != REQ_IMPORT_SAVE && requestCode != REQ_EXPORT_SAVE) return
        if (requestCode == REQ_EXPORT_SAVE && selected == null) {
            statusText.text = "Select the slot again."
            return
        }
        val message = if (selected == null) "Checking IV slot…" else "Exporting ${selected.name}…"
        slotTask(message, {
            if (selected == null) importSaveFromUri(uri) else exportSaveToUri(uri, selected)
        }) { statusText.text = it }
    }

    private fun getInternalSaveDir(): File =
        File(filesDir.canonicalFile, Fold8Ce.PROFILE)

    private fun importSaveFromUri(uri: Uri): String {
        return try {
            val bytes = contentResolver.openInputStream(uri)?.use(FoldSlots::readCandidate)
                ?: return "ERROR: Cannot open selected save"
            val dir = getInternalSaveDir()
            check(dir.canonicalFile == dir.absoluteFile) { "Redirected profile" }
            nativeImportSlot(dir.absolutePath, bytes)
        } catch (e: Exception) {
            "ERROR importing save: ${e.message}"
        }
    }

    private fun exportSaveToUri(uri: Uri, selected: FoldSlots.Export): String {
        return try {
            FoldSlots.export(getInternalSaveDir(), selected) { contentResolver.openOutputStream(uri) }
            "Exported ${selected.name} (${selected.size} bytes)"
        } catch (e: Exception) {
            "ERROR exporting save: ${e.message}"
        }
    }

    private fun applyIntentOverrides(launchIntent: Intent?): Boolean {
        if (launchIntent == null) {
            return false
        }
        if (launchIntent.hasExtra("episode")) {
            val ep = when (launchIntent.getStringExtra("episode")?.lowercase()) {
                "tlad" -> 1; "tbogt" -> 2; else -> 0
            }
            selectEpisode(ep)
        }
        return launchIntent.getBooleanExtra("autoLaunch", false)
    }

    private fun persistPrefs() {
        getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE).edit().apply {
            putInt("episode", selectedEpisode)
            putInt("microHud", microHudSpinner.selectedItemPosition)
            putBoolean("swapAbxy", swapAbxyCheck.isChecked)
            putBoolean("gyroEnabled", gyroCheck.isChecked)
            putInt("gyroSensProgress", gyroSensSeek.progress)
            putBoolean("touchShortcuts", touchShortcutsCheck.isChecked)
            putBoolean("rumbleEnabled", rumbleCheck.isChecked)
            apply()
        }
    }

    private fun loadPrefs() {
        val p = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        selectEpisode(p.getInt("episode", 0))
        gameDirText.text = currentGameDir
        microHudSpinner.setSelection(p.getInt("microHud", 0))
        swapAbxyCheck.isChecked = p.getBoolean("swapAbxy", false)
        gyroCheck.isChecked = p.getBoolean("gyroEnabled", false)
        gyroSensSeek.progress = p.getInt("gyroSensProgress", 4)
        gyroSensText.text = String.format("%.1fx", 0.6f + gyroSensSeek.progress * 0.1f)
        touchShortcutsCheck.isChecked = p.getBoolean("touchShortcuts", true)
        rumbleCheck.isChecked = p.getBoolean("rumbleEnabled", true)
    }

    // ---- Dark AMOLED UI helpers ----

    private fun dp(v: Int): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()

    private fun makeSectionHeader(text: String) = TextView(this).apply {
        this.text = text
        setTextColor(Color.parseColor("#4FC3F7"))
        textSize = 13f
        typeface = Typeface.DEFAULT_BOLD
        setPadding(0, dp(10), 0, dp(4))
    }

    private fun makeSpinner(items: Array<String>): Spinner {
        val adapter = object : ArrayAdapter<String>(this, android.R.layout.simple_spinner_item, items) {
            override fun getView(pos: Int, convertView: View?, parent: ViewGroup): View {
                val tv = super.getView(pos, convertView, parent) as TextView
                tv.setTextColor(Color.WHITE)
                tv.textSize = 12f
                return tv
            }
            override fun getDropDownView(pos: Int, convertView: View?, parent: ViewGroup): View {
                val tv = super.getDropDownView(pos, convertView, parent) as TextView
                tv.setTextColor(Color.WHITE)
                tv.setBackgroundColor(Color.parseColor("#141923"))
                tv.setPadding(dp(12), dp(8), dp(12), dp(8))
                return tv
            }
        }
        return Spinner(this).apply {
            this.adapter = adapter
            isFocusable = true
            background = makeFocusableCardBg("#141923")
            setPadding(dp(8), dp(6), dp(8), dp(6))
        }
    }

    private fun makeLabeledRow(label: String, control: View) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        setPadding(0, dp(3), 0, dp(3))
        addView(TextView(this@MainActivity).apply {
            text = label
            setTextColor(Color.parseColor("#CFD8DC"))
            textSize = 12f
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 0.9f))
        addView(control, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.3f))
    }

    private fun makeCheckBox(label: String, defaultChecked: Boolean) = CheckBox(this).apply {
        text = label
        isChecked = defaultChecked
        setTextColor(Color.parseColor("#ECEFF1"))
        textSize = 12f
        isFocusable = true
    }

    private fun makeButton(label: String, onClick: () -> Unit) = Button(this).apply {
        text = label
        setTextColor(Color.WHITE)
        textSize = 12f
        isAllCaps = false
        isFocusable = true
        background = makeFocusableCardBg("#141923")
        setPadding(dp(10), dp(8), dp(10), dp(8))
        setOnClickListener { onClick() }
    }

    private fun makeFocusableCardBg(fillHex: String): StateListDrawable {
        val normal = GradientDrawable().apply {
            setColor(Color.parseColor(fillHex))
            cornerRadius = dp(6).toFloat()
            setStroke(dp(1), Color.parseColor("#263244"))
        }
        val focused = GradientDrawable().apply {
            setColor(Color.parseColor("#1E2C40"))
            cornerRadius = dp(6).toFloat()
            setStroke(dp(2), Color.parseColor("#4FC3F7"))
        }
        return StateListDrawable().apply {
            addState(intArrayOf(android.R.attr.state_focused), focused)
            addState(intArrayOf(), normal)
        }
    }
}
