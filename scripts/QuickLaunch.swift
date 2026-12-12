import AppKit

let files = FileManager.default
let home = files.homeDirectoryForCurrentUser
let bundle = Bundle.main

func fail(_ message: String) -> Never {
    NSApp.activate(ignoringOtherApps: true)
    let alert = NSAlert()
    alert.messageText = "MineCompanion 无法启动"
    alert.informativeText = message
    alert.runModal()
    exit(1)
}

func setting(_ name: String) -> String {
    let value = ProcessInfo.processInfo.environment[name]
        ?? bundle.object(forInfoDictionaryKey: name) as? String ?? ""
    return (value as NSString).expandingTildeInPath
}

final class Launcher: NSObject, NSApplicationDelegate {
    let task = Process()
    var quitting = false
    var privateGroup = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        let roots = [setting("MINECOMPANION_ROOT"), bundle.bundleURL.deletingLastPathComponent().path]
        guard let root = roots.first(where: { files.fileExists(atPath: $0 + "/desktop/app.py") })
        else { fail("找不到工程。请将应用放回工程根目录，或重新生成应用。") }
        let prefixes = ["~/miniconda3", "~/anaconda3", "~/miniforge3", "~/.conda",
                        "/opt/anaconda3", "/opt/miniconda3", "/opt/homebrew/Caskroom/miniforge/base"]
        let candidates = [setting("MINECOMPANION_PYTHON")] + prefixes.map {
            ($0 as NSString).expandingTildeInPath + "/envs/minecompanion/bin/python"
        }
        guard let python = candidates.first(where: { !$0.isEmpty && files.isExecutableFile(atPath: $0) })
        else { fail("找不到 minecompanion 环境，请在生成应用时指定 Python。") }
        let bin = (python as NSString).deletingLastPathComponent
        let nodes = [setting("MINECOMPANION_NODE"), bin + "/node",
                     "/opt/homebrew/opt/node@22/bin/node", "/usr/local/opt/node@22/bin/node"]
        guard let node = nodes.first(where: { !$0.isEmpty && files.isExecutableFile(atPath: $0) })
        else { fail("找不到 Node.js 22，请检查 minecompanion 环境。") }
        var env = ProcessInfo.processInfo.environment
        env.removeValue(forKey: "PYTHONHOME")
        env.removeValue(forKey: "PYTHONPATH")
        env["CONDA_PREFIX"] = (bin as NSString).deletingLastPathComponent
        env["CONDA_DEFAULT_ENV"] = "minecompanion"
        env["PATH"] = [(node as NSString).deletingLastPathComponent, bin,
                       "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"]
                       .joined(separator: ":")
        env["MINECOMPANION_WRAPPER"] = String(getpid())
        env["MINECOMPANION_ICON"] = bundle.path(forResource: "Companion", ofType: "icns")
        if NSWorkspace.shared.accessibilityDisplayShouldReduceMotion {
            env["MINECOMPANION_REDUCE_MOTION"] = "1"
        }
        task.environment = env
        // Only use the Dock identity when it points to the already selected interpreter.
        let interpreter = URL(fileURLWithPath: python)
        let desktop = URL(fileURLWithPath: root)
            .appendingPathComponent(".local/qt.noindex/MineCompanion.app/Contents/MacOS/MineCompanion")
        task.executableURL = desktop.resolvingSymlinksInPath() == interpreter.resolvingSymlinksInPath()
            ? desktop : interpreter
        task.currentDirectoryURL = URL(fileURLWithPath: root)
        task.arguments = ["-m", "desktop.app"]
        task.terminationHandler = { process in
            DispatchQueue.main.async {
                if process.terminationStatus != 0 {
                    // Foundation starts this task in a separate process group on macOS.
                    // Only signal the verified child group if the Python supervisor died.
                    if self.privateGroup {
                        killpg(process.processIdentifier, SIGTERM)
                    }
                    fail("启动器异常退出。请检查工程位置、Python 3.12、PySide6 及项目依赖。")
                }
                if self.quitting { NSApp.reply(toApplicationShouldTerminate: true) }
                else { NSApp.terminate(nil) }
            }
        }
        signal(SIGUSR1, SIG_IGN)
        do { try task.run() } catch { fail(error.localizedDescription) }
        privateGroup = getpgid(task.processIdentifier) == task.processIdentifier
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if task.isRunning {
            let child = NSRunningApplication(processIdentifier: task.processIdentifier)
            child?.activate(options: [.activateAllWindows])
            kill(task.processIdentifier, SIGUSR1)
        }
        return true
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if !task.isRunning { return .terminateNow }
        quitting = true
        task.terminate()
        return .terminateLater
    }
}

let app = NSApplication.shared
let delegate = Launcher()
app.delegate = delegate
app.run()
