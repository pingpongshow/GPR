package com.gpr1.app.session

import android.content.Context
import android.content.SharedPreferences
import androidx.core.content.edit
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.gpr1.app.core.ColorMap
import com.gpr1.app.core.GainMode
import com.gpr1.app.core.GprConfig
import com.gpr1.app.core.NavConfig
import com.gpr1.app.core.NtripSettings
import com.gpr1.app.core.NtripVersion
import com.gpr1.app.core.ProcessingParams
import java.util.Base64

/** Plain app settings: last host, survey draft, processing, lever arm. */
class AppPreferences(context: Context) {
    private val prefs: SharedPreferences = context.getSharedPreferences("gpr1", Context.MODE_PRIVATE)

    var wifiHost: String
        get() = prefs.getString("wifi_host", DEFAULT_HOST) ?: DEFAULT_HOST
        set(v) = prefs.edit { putString("wifi_host", v) }

    var draftConfig: GprConfig
        get() = prefs.getString("draft_config", null)
            ?.let { runCatching { GprConfig.decode(Base64.getDecoder().decode(it)) }.getOrNull() }
            ?: GprConfig()
        set(v) = prefs.edit { putString("draft_config", Base64.getEncoder().encodeToString(v.encode())) }

    var navConfig: NavConfig
        get() = NavConfig(
            leverXMm = prefs.getInt("lever_x", 0),
            leverYMm = prefs.getInt("lever_y", 0),
            leverZMm = prefs.getInt("lever_z", 0),
            wheelCountsPerM = prefs.getInt("wheel_cpm", 0),
            imuMount = prefs.getInt("imu_mount", 0),
        )
        set(v) = prefs.edit {
            putInt("lever_x", v.leverXMm)
            putInt("lever_y", v.leverYMm)
            putInt("lever_z", v.leverZMm)
            putInt("wheel_cpm", v.wheelCountsPerM)
            putInt("imu_mount", v.imuMount)
        }

    var processing: ProcessingParams
        get() {
            val d = ProcessingParams()
            return ProcessingParams(
                dewow = prefs.getBoolean("p_dewow", d.dewow),
                dewowWindow = prefs.getInt("p_dewow_w", d.dewowWindow),
                backgroundTraces = prefs.getInt("p_bg", d.backgroundTraces),
                gainMode = enumOr(prefs.getString("p_gain", null), d.gainMode),
                gainLinear = prefs.getFloat("p_gain_a", d.gainLinear),
                gainExp = prefs.getFloat("p_gain_b", d.gainExp),
                agcWindow = prefs.getInt("p_agc_w", d.agcWindow),
                contrast = prefs.getFloat("p_contrast", d.contrast),
                colorMap = enumOr(prefs.getString("p_cmap", null), d.colorMap),
                epsR = prefs.getFloat("p_eps", d.epsR.toFloat()).toDouble(),
            )
        }
        set(v) = prefs.edit {
            putBoolean("p_dewow", v.dewow)
            putInt("p_dewow_w", v.dewowWindow)
            putInt("p_bg", v.backgroundTraces)
            putString("p_gain", v.gainMode.name)
            putFloat("p_gain_a", v.gainLinear)
            putFloat("p_gain_b", v.gainExp)
            putInt("p_agc_w", v.agcWindow)
            putFloat("p_contrast", v.contrast)
            putString("p_cmap", v.colorMap.name)
            putFloat("p_eps", v.epsR.toFloat())
        }

    private inline fun <reified T : Enum<T>> enumOr(name: String?, default: T): T =
        name?.let { n -> enumValues<T>().firstOrNull { it.name == n } } ?: default

    companion object {
        const val DEFAULT_HOST = "gpr.local"
    }
}

/** NTRIP caster settings, including the password, in EncryptedSharedPreferences. */
class NtripSettingsStore(private val context: Context) {
    private val prefs: SharedPreferences by lazy { open() }

    private fun open(): SharedPreferences = try {
        create()
    } catch (e: Exception) {
        // A keystore reset (e.g. after a backup restore) leaves undecryptable data behind: start over.
        context.deleteSharedPreferences(FILE)
        create()
    }

    private fun create(): SharedPreferences {
        val key = MasterKey.Builder(context).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build()
        return EncryptedSharedPreferences.create(
            context,
            FILE,
            key,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    fun load(): NtripSettings = NtripSettings(
        host = prefs.getString("host", "") ?: "",
        port = prefs.getInt("port", 2101),
        mountPoint = prefs.getString("mount", "") ?: "",
        user = prefs.getString("user", "") ?: "",
        password = prefs.getString("password", "") ?: "",
        version = if (prefs.getString("version", "V2") == "V1") NtripVersion.V1 else NtripVersion.V2,
    )

    fun save(s: NtripSettings) = prefs.edit {
        putString("host", s.host)
        putInt("port", s.port)
        putString("mount", s.mountPoint)
        putString("user", s.user)
        putString("password", s.password)
        putString("version", s.version.name)
    }

    private companion object {
        const val FILE = "ntrip_secure"
    }
}
