package app.repoferry

import android.content.Context
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

/** Access tokens live only in EncryptedSharedPreferences (Android Keystore-backed). */
class Secrets(ctx: Context) {
    private val prefs = EncryptedSharedPreferences.create(
        ctx, "secrets", MasterKey.Builder(ctx).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build(),
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
    )

    fun load(role: String): String? = prefs.getString(role, null)
    fun save(role: String, token: String) = prefs.edit().putString(role, token).apply()
    fun remove(role: String) = prefs.edit().remove(role).apply()
}
