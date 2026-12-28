#!/usr/bin/env python3
"""Sync the Caelestia Islands theme into local JetBrains IDE plugins."""

from __future__ import annotations

import colorsys
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = SCRIPT_DIR / "templates"
ICONS_DIR = SCRIPT_DIR / "icons"

def xdg_dir(name: str, fallback: str) -> Path:
    return Path(os.environ.get(name) or Path.home() / fallback)


CONFIG_HOME = xdg_dir("XDG_CONFIG_HOME", ".config")
DATA_HOME = xdg_dir("XDG_DATA_HOME", ".local/share")
STATE_HOME = xdg_dir("XDG_STATE_HOME", ".local/state")
JETBRAINS_DATA = DATA_HOME / "JetBrains"
JETBRAINS_CONFIG = CONFIG_HOME / "JetBrains"
SCHEME_PATH = STATE_HOME / "caelestia" / "scheme.json"

PRODUCT_RE = re.compile(r"^[A-Z][A-Za-z0-9]*[0-9]{4}\.[0-9]+$")

FALLBACKS = {
    "green": ("green", "primary", "tertiary"),
    "success": ("success", "green", "tertiary"),
    "teal": ("teal", "sky", "blue"),
    "blue": ("blue", "sapphire", "primary"),
    "red": ("red", "mauve", "pink"),
    "tertiary": ("tertiary", "error", "primary"),
}

DARK_TARGETS = {
    "ci_keyword": ("green", 0.68, 0.90),
    "ci_string": ("success", 0.58, 0.38),
    "ci_number": ("teal", 0.68, 0.62),
    "ci_function": ("blue", 0.68, 0.80),
    "ci_field": ("red", 0.64, 0.65),
    "ci_annotation": ("tertiary", 0.66, 0.80),
    "ci_escape": ("green", 0.72, 0.90),
    "ci_doc": ("success", 0.50, 0.30),
    "ci_doctag": ("success", 0.65, 0.45),
}
LIGHT_TARGETS = {
    "ci_keyword": ("green", 0.40, 0.85),
    "ci_string": ("success", 0.36, 0.45),
    "ci_number": ("teal", 0.40, 0.65),
    "ci_function": ("blue", 0.40, 0.80),
    "ci_field": ("red", 0.38, 0.65),
    "ci_annotation": ("tertiary", 0.40, 0.80),
    "ci_escape": ("green", 0.44, 0.85),
    "ci_doc": ("success", 0.34, 0.35),
    "ci_doctag": ("success", 0.30, 0.50),
}

PLUGIN_XML = """<idea-plugin>
  <id>com.caelestia.islands.theme</id>
  <name>Caelestia Islands Theme</name>
  <version>1.0.0</version>
  <vendor>Caelestia</vendor>

  <depends>com.intellij.modules.platform</depends>

  <extensions defaultExtensionNs="com.intellij">
    <themeProvider id="caelestia.islands.theme" path="/caelestia-islands.theme.json"/>
  </extensions>
</idea-plugin>
"""

LIVE_RELOAD_GROOVY = r"""import com.intellij.ide.plugins.DynamicPlugins
import com.intellij.ide.plugins.PluginManagerCore
import com.intellij.ide.ui.LafManager
import com.intellij.openapi.extensions.PluginId
import com.intellij.openapi.application.ApplicationManager
import java.nio.file.*
import java.time.LocalTime
import java.time.format.DateTimeFormatter

def themeName = "Caelestia Islands"
def providerId = "caelestia.islands.theme"
def pluginId = "com.caelestia.islands.theme"
def watchPath = Paths.get('__WATCH_DIR__')

def watcher = FileSystems.default.newWatchService()
if (!Files.isDirectory(watchPath)) {
    println "Theme directory not found, auto-reloader inactive."
    watcher.close()
    return
}
watchPath.register(
    watcher,
    StandardWatchEventKinds.ENTRY_MODIFY,
    StandardWatchEventKinds.ENTRY_CREATE,
    StandardWatchEventKinds.ENTRY_DELETE
)
println "Auto-reloader active. Watching: ${watchPath}"

def reloadTheme = {
    def active = LafManager.getInstance().currentUIThemeLookAndFeel
    if (active == null || (active.name != themeName && active.id != providerId)) {
        println "Skipping reload for inactive theme '${themeName}' (active: '${active?.name ?: 'unknown'}')."
        return
    }

    def dynamicPlugins = DynamicPlugins.INSTANCE
    def pluginDescriptor = PluginManagerCore.findPlugin(PluginId.getId(pluginId))
    if (pluginDescriptor == null) {
        println "Plugin ID '${pluginId}' not found."
        return
    }

    // IntelliJ 2026.3 removed DynamicPlugins.UnloadPluginOptions and made
    // loadPlugin take a nullable Project. Resolve both APIs reflectively so
    // the same script keeps working across IDE versions.
    def unloadOne = dynamicPlugins.class.methods.find { it.name == 'unloadPlugin' && it.parameterCount == 1 }
    def unloadTwo = dynamicPlugins.class.methods.find { it.name == 'unloadPlugin' && it.parameterCount == 2 }
    boolean unloaded = false
    if (unloadOne != null) {
        unloaded = unloadOne.invoke(dynamicPlugins, [pluginDescriptor] as Object[]) as boolean
    } else if (unloadTwo != null) {
        def optionsType = unloadTwo.parameterTypes[1]
        def options = optionsType.getDeclaredConstructor().newInstance()
        unloaded = unloadTwo.invoke(dynamicPlugins, [pluginDescriptor, options] as Object[]) as boolean
    }

    if (!unloaded) {
        println "Failed to unload theme plugin '${pluginId}'."
        return
    }

    def loadOne = dynamicPlugins.class.methods.find { it.name == 'loadPlugin' && it.parameterCount == 1 }
    def loadTwo = dynamicPlugins.class.methods.find { it.name == 'loadPlugin' && it.parameterCount == 2 }
    boolean loaded = false
    if (loadOne != null) {
        loaded = loadOne.invoke(dynamicPlugins, [pluginDescriptor] as Object[]) as boolean
    } else if (loadTwo != null) {
        loaded = loadTwo.invoke(dynamicPlugins, [pluginDescriptor, null] as Object[]) as boolean
    }
    if (loaded) {
        def now = LocalTime.now().format(DateTimeFormatter.ofPattern('HH:mm:ss'))
        println "Theme '${themeName}' auto-reloaded successfully at ${now}"
    } else {
        println "Failed to load theme plugin '${pluginId}'."
    }
}

def thread = new Thread({
    try {
        while (true) {
            def changed = false
            def key = watcher.take()
            def handle = { k ->
                def watchable = k.watchable()
                def normalized = (watchable instanceof Path) ? watchable.toAbsolutePath().normalize() : watchable
                if (normalized == watchPath.toAbsolutePath().normalize()) {
                    for (def event : k.pollEvents()) {
                        if (event.kind() == StandardWatchEventKinds.OVERFLOW) continue
                        def filename = event.context()?.toString()
                        if (filename == "caelestia-islands.theme.json" || filename == "caelestia-islands.theme.xml") {
                            changed = true
                        }
                    }
                }
                return k.reset()
            }
            if (!handle(key)) break
            Thread.sleep(300)
            while (true) {
                def extra = watcher.poll()
                if (extra == null) break
                if (!handle(extra)) return
            }
            if (changed) {
                ApplicationManager.application.invokeLater {
                    try {
                        reloadTheme()
                    } catch (Throwable t) {
                        println "Theme auto-reload failed: ${t}"
                    }
                }
            }
        }
    } catch (java.nio.file.ClosedWatchServiceException ignored) {
    } finally {
        try { watcher.close() } catch (Throwable ignored) {}
    }
} as Runnable)
thread.daemon = true
try {
    if (binding.hasVariable("pluginDisposable") && pluginDisposable != null) {
        def stopWatcher = { try { watcher.close() } catch (Throwable ignored) {} }
        com.intellij.openapi.util.Disposer.register(pluginDisposable, { stopWatcher() } as com.intellij.openapi.Disposable)
    }
} catch (Throwable ignored) {
}
thread.start()
"""


def pick(cols: dict[str, str], base: str) -> str:
    for name in FALLBACKS.get(base, (base,)):
        if name in cols:
            return cols[name]
    return cols.get("primary", "ffffff")


def to_rgb(hx: str) -> list[float]:
    return [int(hx[i : i + 2], 16) / 255 for i in (0, 2, 4)]


def from_rgb(rgb: list[float]) -> str:
    return "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in rgb)


def luminance(hx: str) -> float:
    rgb = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in to_rgb(hx)]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def contrast(a: str, b: str) -> float:
    l1, l2 = sorted((luminance(a), luminance(b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def adjust(hx: str, target_l: float, target_s: float, bg: str) -> str:
    h, _l, _s = colorsys.rgb_to_hls(*to_rgb(hx))
    dark_bg = luminance(bg) < 0.5
    l = target_l
    out = from_rgb(colorsys.hls_to_rgb(h, l, target_s))
    # Guarantee readable contrast even for unusual palettes.
    for _ in range(40):
        if contrast(out, bg) >= 4.8:
            break
        l += 0.02 if dark_bg else -0.02
        l = max(0.05, min(0.95, l))
        out = from_rgb(colorsys.hls_to_rgb(h, l, target_s))
    return out


def syntax_palette(cols: dict[str, str], mode: str) -> dict[str, str]:
    bg = cols.get("surface", "000000")
    targets = LIGHT_TARGETS if mode == "light" else DARK_TARGETS
    derived = {
        "ci_text": cols.get("onSurface", "ffffff"),
        "ci_type": cols.get("secondary", cols.get("onSurface", "ffffff")),
        "ci_comment": cols.get("outline", cols.get("onSurfaceVariant", "888888")),
        "ci_punct": cols.get("onSurfaceVariant", cols.get("onSurface", "cccccc")),
        "ci_operator": cols.get("onSurface", "ffffff"),
        "ci_error": cols.get("error", "ff5555"),
    }
    for token, (base, tl, ts) in targets.items():
        derived[token] = adjust(pick(cols, base), tl, ts, bg)
    return derived


def render(template: Path, replacements: dict[str, str]) -> str:
    text = template.read_text()
    for key, value in replacements.items():
        text = text.replace(key, value)
    leftover = re.findall(r"\{\{[^}]*\}\}|__[A-Z0-9_]+__", text)
    if leftover:
        raise SystemExit(f"unresolved placeholders in {template.name}: {sorted(set(leftover))[:5]}")
    return text


def write_if_changed(path: Path, content: str, mode: int = 0o644) -> None:
    if path.exists() and path.read_text() == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(content)
    tmp.chmod(mode)
    tmp.replace(path)


def find_products() -> list[tuple[str, Path]]:
    if not JETBRAINS_DATA.is_dir():
        return []
    products = []
    for entry in sorted(JETBRAINS_DATA.iterdir()):
        if not entry.is_dir() or not PRODUCT_RE.match(entry.name):
            continue
        config_dir = JETBRAINS_CONFIG / entry.name
        if config_dir.is_dir():
            products.append((entry.name, entry))
    return products


def ensure_live_reload(product: str, classes_dir: Path) -> bool:
    if not (JETBRAINS_DATA / product / "LivePlugin").is_dir():
        return False
    script_dir = JETBRAINS_CONFIG / product / "live-plugins" / "reload-caelestia-islands"
    script = script_dir / "plugin.groovy"
    watch_dir = str(classes_dir).replace("\\", "\\\\").replace("'", "\\'")
    write_if_changed(script, LIVE_RELOAD_GROOVY.replace("__WATCH_DIR__", watch_dir))
    return True


def main() -> int:
    if not SCHEME_PATH.is_file():
        print(f"error: missing {SCHEME_PATH}; run `caelestia scheme set` first", file=sys.stderr)
        return 1

    scheme = json.loads(SCHEME_PATH.read_text())
    cols: dict[str, str] = scheme.get("colours", {})
    mode = scheme.get("mode", "dark")
    dark = mode != "light"
    parent_theme = "Islands Dark" if dark else "Islands Light"
    parent_scheme = "Darcula" if dark else "Default"

    replacements = {
        "__DARK_MODE__": "true" if dark else "false",
        "__PARENT_THEME__": parent_theme,
        "__PARENT_SCHEME__": parent_scheme,
    }
    derived = syntax_palette(cols, mode)

    for token, value in derived.items():
        replacements[f"{{{{ {token}.hex }}}}"] = value
    for name, value in cols.items():
        replacements[f"{{{{ {name}.hex }}}}"] = value

    theme_json = render(TEMPLATES_DIR / "caelestia-islands.theme.json", replacements)
    theme_xml = render(TEMPLATES_DIR / "caelestia-islands.theme.xml", replacements)

    icon = (ICONS_DIR / "pluginIcon.svg").read_bytes()
    icon_dark = (ICONS_DIR / "pluginIcon_dark.svg").read_bytes()

    found = 0
    for product, product_dir in find_products():
        classes_dir = product_dir / "Caelestia Islands" / "classes"
        meta_dir = classes_dir / "META-INF"
        meta_dir.mkdir(parents=True, exist_ok=True)
        for name, content in (("pluginIcon.svg", icon), ("pluginIcon_dark.svg", icon_dark)):
            path = meta_dir / name
            if not path.exists() or path.read_bytes() != content:
                path.write_bytes(content)

        write_if_changed(meta_dir / "plugin.xml", PLUGIN_XML)
        write_if_changed(classes_dir / "caelestia-islands.theme.json", theme_json)
        write_if_changed(classes_dir / "caelestia-islands.theme.xml", theme_xml)

        # A stale user copy of the editor scheme stores old file-status colours.
        user_scheme = JETBRAINS_CONFIG / product / "colors" / "_@user_Caelestia Islands.icls"
        if user_scheme.exists():
            backup = user_scheme.with_name(user_scheme.name + ".caelestia-backup")
            n = 1
            while backup.exists():
                backup = user_scheme.with_name(f"{user_scheme.name}.caelestia-backup.{n}")
                n += 1
            user_scheme.rename(backup)
            print(f"backed up user editor scheme: {user_scheme} -> {backup}")

        reloaded = ensure_live_reload(product, classes_dir)
        suffix = " + live reload" if reloaded else ""
        print(f"synced Caelestia Islands: {product}{suffix}")
        found += 1

    if found == 0:
        print("No JetBrains IDE data directories found; nothing to sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
