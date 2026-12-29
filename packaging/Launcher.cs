using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("页寻")]
[assembly: AssemblyProduct("Yexun")]
[assembly: AssemblyVersion("0.3.0.0")]
[assembly: AssemblyFileVersion("0.3.0.0")]

class Launcher {
    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        string root = AppDomain.CurrentDomain.BaseDirectory;
        if (args.Length == 1 && args[0] == "--pick") {
            using (var dialog = new FolderBrowserDialog()) {
                dialog.Description = "选择要加入页寻的文档文件夹";
                dialog.ShowNewFolderButton = false;
                if (dialog.ShowDialog() == DialogResult.OK) {
                    byte[] data = Encoding.UTF8.GetBytes(dialog.SelectedPath);
                    using (var output = Console.OpenStandardOutput()) output.Write(data, 0, data.Length);
                }
            }
            return 0;
        }
        // A background smoke test uses the launch path without opening a window or touching a user's library.
        bool test = args.Length == 2 && args[0] == "--check" && Path.IsPathRooted(args[1]);
        if (args.Length != 0 && !test) return 2;
        try {
            string command = "-B -X utf8 app.py";
            if (test) command += " --verify --data \"" + Path.GetFullPath(args[1]).TrimEnd('\\') + "\"";
            var info = new ProcessStartInfo(Path.Combine(root, @"runtime\python.exe"), command);
            info.WorkingDirectory = root;
            info.CreateNoWindow = true;
            info.UseShellExecute = false;
            info.EnvironmentVariables.Remove("YEXUN_MODEL_DIR");
            using (Process child = Process.Start(info)) {
                child.WaitForExit();
                if (test || child.ExitCode == 0) return child.ExitCode;
            }
        } catch (Exception) { if (test) return 1; }
        MessageBox.Show("页寻无法启动。请确认安装文件完整，并使用创建索引的 Windows 账户登录。请保留原数据目录。",
                        "页寻", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return 1;
    }
}
