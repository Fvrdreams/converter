// The Converter.exe people open. The app itself lives in the "app" folder beside it.
// This checks what the app needs, fixes or explains what is missing, then starts it.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Converter")]
[assembly: AssemblyProduct("Converter")]
[assembly: AssemblyDescription("Converts images, PDFs, video and audio")]
[assembly: AssemblyVersion("1.1.0.0")]

static class Launcher
{
    const string WebView2 = @"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}";

    [STAThread]
    static int Main()
    {
        Application.EnableVisualStyles();
        string app = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "app");
        string exe = Path.Combine(app, "Converter.exe");
        if (!File.Exists(exe) || !Directory.Exists(Path.Combine(app, "_internal")))
            return Fail("Converter can't find its \"app\" folder.\n\n" +
                "If you opened it from inside the zip, close the zip, right-click it and choose Extract All. " +
                "Then open Converter.exe in the extracted folder.\n\n" +
                "If you moved Converter.exe, put it back next to the \"app\" folder. To open it from the desktop, make a shortcut instead.");
        try
        {
            if (!HasWebView2() && !InstallWebView2(Path.Combine(app, "MicrosoftEdgeWebview2Setup.exe"))) return 1;
            Run(exe, "");
            return 0;
        }
        catch (Exception e)
        {
            return Fail("Windows didn't let Converter start.\n\n" + e.Message +
                "\n\nIf an antivirus program removed a file, extract the zip again and allow Converter.");
        }
    }

    // CreateProcess, not the shell, so Windows asks about the download once and not twice.
    static Process Run(string exe, string arguments)
    {
        return Process.Start(new ProcessStartInfo(exe, arguments) { UseShellExecute = false, WorkingDirectory = Path.GetDirectoryName(exe) });
    }

    static bool HasWebView2()
    {
        if (Environment.GetEnvironmentVariable("CONVERTER_TEST_NO_WEBVIEW2") == "1") return false;
        return Installed(Registry.CurrentUser, @"SOFTWARE\" + WebView2) || Installed(Registry.LocalMachine, @"SOFTWARE\WOW6432Node\" + WebView2);
    }

    static bool Installed(RegistryKey root, string path)
    {
        using (RegistryKey key = root.OpenSubKey(path))
        {
            string version = key == null ? null : key.GetValue("pv") as string;
            return !string.IsNullOrEmpty(version) && version != "0.0.0.0";
        }
    }

    static bool InstallWebView2(string setup)
    {
        if (MessageBox.Show("Converter needs Microsoft Edge WebView2, a free Microsoft component this PC doesn't have.\n\n" +
                "Install it now? It needs an internet connection and takes about a minute.",
                "Converter", MessageBoxButtons.OKCancel, MessageBoxIcon.Information) != DialogResult.OK) return false;
        using (Process p = Run(setup, "/install")) p.WaitForExit();
        if (HasWebView2()) return true;
        Fail("WebView2 wasn't installed, so Converter can't start.\n\nCheck the internet connection and open Converter again.");
        return false;
    }

    static int Fail(string message)
    {
        MessageBox.Show(message, "Converter", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        return 1;
    }
}
