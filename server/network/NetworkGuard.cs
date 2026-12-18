using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Web.Script.Serialization;

// Uses a dynamic WFP session. Closing this process removes its own filters.
// No Windows Firewall profile or other application's policy is modified.
internal static class NetworkGuard {
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    private struct Display { [MarshalAs(UnmanagedType.LPWStr)] public string name; [MarshalAs(UnmanagedType.LPWStr)] public string description; }
    [StructLayout(LayoutKind.Sequential)] private struct Blob { public uint size; public IntPtr data; }
    [StructLayout(LayoutKind.Explicit, Size=16)] private struct Value { [FieldOffset(0)] public uint type; [FieldOffset(8)] public IntPtr pointer; [FieldOffset(8)] public uint uint32; [FieldOffset(8)] public byte uint8; }
    [StructLayout(LayoutKind.Sequential)] private struct Condition { public Guid key; public uint match; public Value value; }
    [StructLayout(LayoutKind.Explicit, Size=20)] private struct Action { [FieldOffset(0)] public uint type; [FieldOffset(4)] public Guid key; }
    [StructLayout(LayoutKind.Sequential)] private struct Session { public Guid key; public Display display; public uint flags; public uint timeout; public uint process; public IntPtr sid; public IntPtr username; public int kernelMode; }
    [StructLayout(LayoutKind.Sequential)] private struct SubLayer { public Guid key; public Display display; public uint flags; public IntPtr provider; public Blob data; public ushort weight; }
    [StructLayout(LayoutKind.Sequential)] private struct Filter {
        public Guid key; public Display display; public uint flags; public IntPtr provider; public Blob providerData;
        public Guid layer; public Guid subLayer; public Value weight; public uint conditionCount; public IntPtr conditions;
        public Action action; public Guid context; public IntPtr reserved; public ulong id; public Value effectiveWeight;
    }
    [DllImport("fwpuclnt.dll", CharSet=CharSet.Unicode)] private static extern uint FwpmEngineOpen0(string server, uint authentication, IntPtr identity, ref Session session, out IntPtr engine);
    [DllImport("fwpuclnt.dll")] private static extern uint FwpmEngineClose0(IntPtr engine);
    [DllImport("fwpuclnt.dll")] private static extern uint FwpmSubLayerAdd0(IntPtr engine, ref SubLayer layer, IntPtr security);
    [DllImport("fwpuclnt.dll", CharSet=CharSet.Unicode)] private static extern uint FwpmGetAppIdFromFileName0(string path, out IntPtr appId);
    [DllImport("fwpuclnt.dll")] private static extern uint FwpmFilterAdd0(IntPtr engine, ref Filter filter, IntPtr security, out ulong id);
    [DllImport("fwpuclnt.dll")] private static extern void FwpmFreeMemory0(ref IntPtr memory);
    private static readonly Guid AppIdKey = new Guid("d78e1e87-8644-4ea5-9437-d809ecefc971");
    private static readonly Guid FlagsKey = new Guid("632ce23b-5167-435c-86d7-e903684aa80c");
    private static readonly Guid[] Layers = {
        new Guid("c38d57d1-05a7-4c33-904f-7fbceee60e82"),
        new Guid("4a72393b-319f-44bc-84c3-ba54dcb3b6b4"),
        new Guid("e1cd9fe7-f4b5-4273-96c0-592e487b8650"),
        new Guid("a3b42c97-9f04-4672-b87e-cee9c483257f")
    };
    private static void Check(uint result, string operation) { if(result != 0) throw new InvalidOperationException(operation + " failed: 0x" + result.ToString("X8")); }
    private static void WriteJson(string path, object value) {
        string temp = path + ".tmp";
        File.WriteAllText(temp, new JavaScriptSerializer().Serialize(value));
        if(File.Exists(path)) File.Delete(path);
        File.Move(temp, path);
    }
    private static void AddProgram(IntPtr engine, Guid subLayer, string path, List<ulong> ids) {
        if(!File.Exists(path)) throw new FileNotFoundException("Protected executable missing", path);
        IntPtr appId;
        Check(FwpmGetAppIdFromFileName0(path, out appId), "AppId");
        int size = Marshal.SizeOf(typeof(Condition));
        IntPtr conditions = Marshal.AllocHGlobal(size * 2);
        try {
            Condition app = new Condition { key=AppIdKey, match=0, value=new Value { type=12, pointer=appId } };
            // FWP_MATCH_FLAGS_NONE_SET=8, FWP_CONDITION_FLAG_IS_LOOPBACK=1.
            Condition nonLocal = new Condition { key=FlagsKey, match=8, value=new Value { type=3, uint32=1 } };
            Marshal.StructureToPtr(app, conditions, false);
            Marshal.StructureToPtr(nonLocal, IntPtr.Add(conditions, size), false);
            foreach(Guid layer in Layers) {
                Filter filter = new Filter {
                    key=Guid.NewGuid(), display=new Display { name="WWS Offline - " + Path.GetFileName(path), description="Block non-loopback traffic for the independent offline copy" },
                    layer=layer, subLayer=subLayer, weight=new Value { type=1, uint8=15 }, conditionCount=2, conditions=conditions,
                    action=new Action { type=0x1001 }
                };
                ulong id;
                Check(FwpmFilterAdd0(engine, ref filter, IntPtr.Zero, out id), "FilterAdd " + Path.GetFileName(path));
                ids.Add(id);
            }
        } finally { Marshal.FreeHGlobal(conditions); FwpmFreeMemory0(ref appId); }
    }
    private static string RunProbe(string directory) {
        var info = new ProcessStartInfo(Path.Combine(directory,"NetworkProbe.exe"),"--expect-block") {
            UseShellExecute=false, CreateNoWindow=true, RedirectStandardOutput=true, RedirectStandardError=true
        };
        using(var probe=Process.Start(info)) {
            if(!probe.WaitForExit(15000)) { probe.Kill(); throw new InvalidOperationException("Network probe timed out"); }
            string text=probe.StandardOutput.ReadToEnd().Trim();
            if(probe.ExitCode!=0) throw new InvalidOperationException("Network probe failed: " + text + probe.StandardError.ReadToEnd());
            return text;
        }
    }
    public static int Main(string[] args) {
        string ownDirectory=Path.GetDirectoryName(typeof(NetworkGuard).Assembly.Location);
        string root=Directory.GetParent(ownDirectory).FullName;
        string sessionDirectory=null;
        IntPtr engine=IntPtr.Zero;
        try {
            if(IntPtr.Size!=8 || Marshal.SizeOf(typeof(Filter))!=200 || Marshal.SizeOf(typeof(Condition))!=40 || Marshal.SizeOf(typeof(Session))!=72) throw new InvalidOperationException("Unexpected native WFP layout");
            bool selfTest=args.Length==1 && args[0]=="--self-test";
            if(!selfTest) {
                if(args.Length!=1) throw new ArgumentException("Expected a session directory");
                sessionDirectory=Path.GetFullPath(args[0]);
                string sessionRoot=Path.Combine(root,"network-sessions") + Path.DirectorySeparatorChar;
                if(!sessionDirectory.StartsWith(sessionRoot,StringComparison.OrdinalIgnoreCase)) throw new ArgumentException("Session directory outside task root");
                Directory.CreateDirectory(sessionDirectory);
            }
            Session session=new Session { key=Guid.NewGuid(), display=new Display { name="WWS Offline temporary network isolation" }, flags=1 };
            Check(FwpmEngineOpen0(null,10,IntPtr.Zero,ref session,out engine),"EngineOpen");
            Guid layerKey=Guid.NewGuid();
            SubLayer subLayer=new SubLayer { key=layerKey, display=new Display { name="WWS Offline independent client" }, weight=65535 };
            Check(FwpmSubLayerAdd0(engine,ref subLayer,IntPtr.Zero),"SubLayerAdd");
            var ids=new List<ulong>();
            string client=Path.Combine(root,"client");
            string bin=Path.Combine(client,"bin","1219756");
            foreach(string path in new[] { Path.Combine(bin,"WorldOfWarships.exe"), Path.Combine(bin,"cef","cef_browser_process.exe"), Path.Combine(bin,"WargamingErrorMonitor.exe"), Path.Combine(ownDirectory,"NetworkProbe.exe") }) AddProgram(engine,layerKey,path,ids);
            string probeResult=RunProbe(ownDirectory);
            var ready=new { state="verified", guardPid=Process.GetCurrentProcess().Id, filterIds=ids, probe=probeResult, utc=DateTime.UtcNow.ToString("o"), scope="independent client only; loopback allowed; IPv4 and IPv6 non-loopback blocked" };
            if(selfTest) { WriteJson(Path.Combine(ownDirectory,"self-test-result.json"),ready); return 0; }
            WriteJson(Path.Combine(sessionDirectory,"ready.json"),ready);
            string processFile=Path.Combine(sessionDirectory,"game.pid");
            DateTime deadline=DateTime.UtcNow.AddSeconds(120);
            while(!File.Exists(processFile)) {
                if(DateTime.UtcNow>deadline || File.Exists(Path.Combine(sessionDirectory,"stop.flag"))) throw new InvalidOperationException("Game did not start within the guarded session");
                Thread.Sleep(200);
            }
            int gameId=int.Parse(File.ReadAllText(processFile).Trim());
            using(Process game=Process.GetProcessById(gameId)) {
                if(!String.Equals(game.MainModule.FileName,Path.Combine(bin,"WorldOfWarships.exe"),StringComparison.OrdinalIgnoreCase)) throw new InvalidOperationException("Session PID is not the independent game executable");
                game.WaitForExit();
            }
            return 0;
        } catch(Exception error) {
            string directory=sessionDirectory ?? ownDirectory;
            try { WriteJson(Path.Combine(directory,"error.json"),new { state="failed", error=error.ToString(), utc=DateTime.UtcNow.ToString("o") }); } catch { }
            return 1;
        } finally {
            if(engine!=IntPtr.Zero) FwpmEngineClose0(engine);
            if(sessionDirectory!=null) { try { File.WriteAllText(Path.Combine(sessionDirectory,"closed.txt"),DateTime.UtcNow.ToString("o")); } catch { } }
        }
    }
}

