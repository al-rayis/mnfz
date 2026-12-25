// Windows 11 launcher. Requires the inbox WebView2 runtime.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class Reader : Form {
    readonly Process service = new Process();
    readonly WebView2 browser = new WebView2();
    const string Origin = "http://127.0.0.1:49376";
    readonly bool test;
    bool closing, started;

    public Reader(bool smokeTest) {
        test = smokeTest;
        Text = "Mnfz";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        MinimumSize = new Size(820, 560);
        Size = new Size(1220, 820);
        var status = new Label { Text = "Opening your library…", Dock = DockStyle.Fill,
            TextAlign = ContentAlignment.MiddleCenter, Font = new Font("Segoe UI", 15) };
        Controls.Add(status);
        browser.Dock = DockStyle.Fill;
        Controls.Add(browser);
        Shown += StartReader;
        FormClosing += (s,e) => {
            closing = true;
            if (started && !service.HasExited) {
                service.StandardInput.Close();
                if (!service.WaitForExit(3000)) service.Kill();
            }
        };
    }

    void Fail(string error) {
        if (closing) return;
        Environment.ExitCode = 1;
        if (test) File.WriteAllText("smoke-error.txt", error);
        else MessageBox.Show(this, error, "Mnfz", MessageBoxButtons.OK, MessageBoxIcon.Error);
        Close();
    }

    async void StartReader(object sender, EventArgs e) {
        try {
            var root = AppDomain.CurrentDomain.BaseDirectory;
            var info = new ProcessStartInfo(Path.Combine(root, @"runtime\python.exe"), "-B -u -X utf8 server.py") {
                WorkingDirectory = root, CreateNoWindow = true, UseShellExecute = false,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
            };
            var token = Guid.NewGuid().ToString("N") + Guid.NewGuid().ToString("N");
            service.StartInfo = info;
            service.EnableRaisingEvents = true;
            service.Exited += (s, args) => {
                if (!closing && !IsDisposed) BeginInvoke((Action)(() => Fail("The local reader stopped. Close other copies of Mnfz and reopen the app.")));
            };
            service.ErrorDataReceived += (s, args) => {
                if (test && args.Data != null) File.AppendAllText("smoke-log.txt", args.Data + Environment.NewLine);
            };
            started = service.Start();
            service.BeginErrorReadLine();
            service.StandardInput.WriteLine(token);
            Task<string> ready = service.StandardOutput.ReadLineAsync();
            if (await Task.WhenAny(ready, Task.Delay(90000)) != ready || await ready != "READY 49376")
                throw new Exception("Mnfz couldn't start. Please close any other copy and try again.");
            if (closing) return;
            var data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Mnfz", "WebView");
            var env = await CoreWebView2Environment.CreateAsync(null, data);
            await browser.EnsureCoreWebView2Async(env);
            var core = browser.CoreWebView2;
            var cookie = core.CookieManager.CreateCookie("mnfz_window", token, "127.0.0.1", "/");
            cookie.IsHttpOnly = true;
            cookie.SameSite = CoreWebView2CookieSameSiteKind.Strict;
            core.CookieManager.AddOrUpdateCookie(cookie);
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.AreDevToolsEnabled = false;
            core.NavigationStarting += (s,args) => {
                if (!args.Uri.StartsWith(Origin + "/", StringComparison.Ordinal)) {
                    args.Cancel = true;
                    if (args.Uri.StartsWith("https://", StringComparison.OrdinalIgnoreCase)
                        || args.Uri.StartsWith("http://", StringComparison.OrdinalIgnoreCase)) {
                        try { Process.Start(new ProcessStartInfo(args.Uri) { UseShellExecute = true }); } catch {}
                    }
                }
            };
            core.NewWindowRequested += (s,args) => {
                args.Handled = true;
                if (args.Uri.StartsWith(Origin + "/", StringComparison.Ordinal)) core.Navigate(args.Uri);
                else if (args.Uri.StartsWith("https://", StringComparison.OrdinalIgnoreCase)
                         || args.Uri.StartsWith("http://", StringComparison.OrdinalIgnoreCase)) {
                    try { Process.Start(new ProcessStartInfo(args.Uri) { UseShellExecute = true }); } catch {}
                }
            };
            core.NavigationCompleted += async (s,args) => {
                if (!args.IsSuccess) { Fail("The library did not open. Please restart Mnfz."); return; }
                browser.BringToFront();
                browser.Focus();
                if (!test) return;
                try {
                    var ok = await core.ExecuteScriptAsync("document.getElementById('libraryHome') !== null && currentLibraryOwner() === 'desktop'");
                    if (ok != "true") { Fail("Offline library did not initialize"); return; }
                    await core.ExecuteScriptAsync(@"(async () => {
                        try {
                          await openLibraryDb();
                          await import('/pdfjs/pdf.min.mjs');
                          const result = await fetch('/voices');
                          const voices = (await result.json()).voices;
                          window.testResult = voices.length === 11 ? 'ok' : 'Unexpected voice count ' + voices.length;
                        } catch (e) { window.testResult = String(e); }
                    })()");
                    for (int i = 0; i < 120; i++) {
                        await Task.Delay(250);
                        var value = await core.ExecuteScriptAsync("window.testResult");
                        if (value == "null") continue;
                        if (value != "\"ok\"") { Fail(value); return; }
                        Close();
                        return;
                    }
                    Fail("WebView test timeout");
                } catch (Exception ex) { Fail(ex.ToString()); }
            };
            core.Navigate(Origin + "/");
        } catch (WebView2RuntimeNotFoundException) {
            Fail("This PC needs the Microsoft Edge WebView2 Runtime included with Windows 11. Please repair it in Windows Settings.");
        } catch (Exception ex) { Fail(test ? ex.ToString() : ex.Message); }
    }

    [STAThread]
    static void Main(string[] args) {
        bool first;
        using (var guard = new Mutex(true, @"Local\tech.mnfz.reader", out first)) {
            if (!first) { MessageBox.Show("Mnfz is already running.", "Mnfz"); return; }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new Reader(Array.IndexOf(args, "--smoke-test") >= 0));
        }
    }
}
