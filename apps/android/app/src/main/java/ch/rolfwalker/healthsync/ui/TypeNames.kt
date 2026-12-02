package ch.rolfwalker.healthsync.ui

import android.content.Context
import kotlinx.serialization.json.*
import java.util.Locale

private var names: Map<String, Pair<String, String>>? = null

/** Anzeigename eines Datentyps aus dem Katalog (assets/catalog.json, von generate.py erzeugt). */
fun typeName(context: Context, type: String): String {
    val all = names ?: context.assets.open("catalog.json").bufferedReader().use { reader ->
        Json.parseToJsonElement(reader.readText()).jsonObject.getValue("types").jsonArray.associate {
            val t = it.jsonObject
            val name = t.getValue("name").jsonObject
            t.getValue("id").jsonPrimitive.content to (name.getValue("de").jsonPrimitive.content to name.getValue("en").jsonPrimitive.content)
        }
    }.also { names = it }
    val pair = all[type] ?: return type
    return if (Locale.getDefault().language == "de") pair.first else pair.second
}
