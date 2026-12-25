using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyTitle("OrbitLab")]
[assembly: AssemblyProduct("OrbitLab")]
[assembly: AssemblyDescription("OrbitLab isolated packaging test")]
[assembly: AssemblyVersion("2.3.1.0")]
[assembly: AssemblyFileVersion("2.3.1.0")]
internal static class Program {
  [STAThread]
  static int Main(string[] args) {
    try {
      string root = AppDomain.CurrentDomain.BaseDirectory;
      string py = Path.Combine(root, @"runtime\python.exe");
      string gmat = Path.Combine(root, @"tools\gmat\bin\GmatConsole.exe");
      if (!File.Exists(py) || !File.Exists(gmat)) throw new Exception("The Python or GMAT runtime is missing.");
      bool test = args.Length == 1 && args[0] == "--self-test";
      var s = new ProcessStartInfo(py, test ? "-I -B scripts\\packaging_smoke.py" : "-I -B scripts\\desktop_app.py --demo");
      s.WorkingDirectory = root;
      s.UseShellExecute = false;
      s.CreateNoWindow = true;
      s.EnvironmentVariables["ORBITLAB_V3"] = "1";
      s.EnvironmentVariables["ORBITLAB_LOCAL_BETA"] = "1";
      s.EnvironmentVariables["ORBITLAB_MINISTRAL_CANARY"] = "0";
      s.EnvironmentVariables["ORBITLAB_DEMO_MODE"] = "true";
      s.EnvironmentVariables["ORBITLAB_RUN_DIR"] = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"OrbitLab-Packaging-Test\runs");
      s.EnvironmentVariables["GMAT_PATH"] = gmat;
      s.EnvironmentVariables["PYTHONUTF8"] = "1";
      foreach (string key in new string[]{"ORBITLAB_ACCOUNT_GATEWAY","ORBITLAB_PATCH_APP","ORBITLAB_PATCH_REVISION","ORBITLAB_PATCH_BASE_REVISION","CLERK_SECRET_KEY","MODAL_TOKEN_ID","MODAL_TOKEN_SECRET","HF_TOKEN"}) s.EnvironmentVariables.Remove(key);
      using (var child = Process.Start(s)) {
        child.WaitForExit();
        if (child.ExitCode != 0 && !test) MessageBox.Show("OrbitLab could not start. Check the bundled runtime and GMAT files.", "OrbitLab", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return child.ExitCode;
      }
    } catch (Exception) {
      if (args.Length != 1 || args[0] != "--self-test") MessageBox.Show("OrbitLab could not start. Please check the complete installation.", "OrbitLab", MessageBoxButtons.OK, MessageBoxIcon.Error);
      return 1;
    }
  }
}