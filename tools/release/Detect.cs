using System;
using System.IO;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

namespace Offline0712 {
    enum SourceKind { Upgrade, Current, Stock, Blocked, None }
    sealed class Choice {
        public readonly SourceKind Kind;
        public readonly string Root, Problem;
        public Choice(SourceKind kind,string dir,string message="") {Kind=kind;Root=dir;Problem=message;}
        public string Heading {
            get {
                switch(Kind) {
                    case SourceKind.Upgrade:return "旧版离线端";
                    case SourceKind.Current:return "已是最新版";
                    case SourceKind.Stock:return "原版客户端";
                    case SourceKind.Blocked:return "需要检查";
                    default:return "选择目录";
                }
            }
        }
    }
    sealed partial class Install {
        static bool StockVersion(string root) {
            string version=FileVersionInfo.GetVersionInfo(Under(root,Exe)).ProductVersion;
            return Regex.Replace(version??"","[, ]+",".")=="0.7.12.1219756";
        }
        static bool CurrentVersion(string digest) {return digest==BuildInfo.Hash || digest==BuildInfo.SameGame;}
        static bool OfflineHint(string dir) {
            return File.Exists(Path.Combine(dir,Marker)) || File.Exists(Path.Combine(dir,"Start-0712.cmd"));
        }
        static Choice OfflineChoice(string dir) {
            try {
                Check(Own(dir) && File.Exists(Under(dir,Client+Exe)),"离线端缺少程序或安装记录，请核对目录。");
                Check((File.GetAttributes(dir)&FileAttributes.ReparsePoint)==0,"请直接选择原安装目录。");
                string stamp=CheckedPath(dir,Marker);
                Check(new FileInfo(stamp).Length<512,"无法识别当前安装记录。");
                var lines=File.ReadAllLines(stamp,Utf8);
                if(lines.Length==2 && lines[0]=="Offline0712" && CurrentVersion(lines[1]))
                    return new Choice(SourceKind.Current,dir);
                return new Choice(SourceKind.Upgrade,UpdateTarget(dir));
            } catch(Exception e) {return new Choice(SourceKind.Blocked,dir,e.Message);}
        }
        static Choice StockChoice(string dir) {
            try {
                if(File.Exists(Path.Combine(dir,@"bin\1219756\res_mods\0.7.12.0\scripts_config.xml")) ||
                   File.Exists(Path.Combine(dir,@"bin\1219756\res_mods\0.7.12.0\scripts.zip")))
                    return new Choice(SourceKind.Blocked,dir,"这是已修改的客户端。更新时请选择有 Start-0712.cmd 的安装目录。");
                if(!StockVersion(dir))return new Choice(SourceKind.Blocked,dir,"版本不匹配，首次安装需要 Steam 原版 0.7.12.1219756。");
                return new Choice(SourceKind.Stock,dir);
            } catch(Exception e) {return new Choice(SourceKind.Blocked,dir,e.Message);}
        }
        // Always recognize the enclosing installation before inspecting the copy of
        // the client under server\client. Also accept a pasted executable or launcher.
        public static Choice Identify(string input) {
            if(String.IsNullOrWhiteSpace(input))return new Choice(SourceKind.None,"");
            string original=Full(input);
            if(File.Exists(original))original=Path.GetDirectoryName(original);
            if(!Directory.Exists(original))return new Choice(SourceKind.Blocked,original,"找不到这个文件夹，请重新选择。");
            string dir=original;
            for(int i=0;i<12 && dir!=null;i++,dir=Path.GetDirectoryName(dir)) {
                if(OfflineHint(dir))return OfflineChoice(dir);
                if(Candidate(dir) && i<=2) {
                    var parent=Directory.GetParent(dir);
                    if(parent!=null && parent.Name.Equals("server",IgnoreCase) && parent.Parent!=null && OfflineHint(parent.Parent.FullName))
                        return OfflineChoice(parent.Parent.FullName);
                    return StockChoice(dir);
                }
            }
            var child=Target(original);
            if(OfflineHint(child))return OfflineChoice(child);
            string stock=Normalize(original);
            if(Candidate(stock))return StockChoice(stock);
            return new Choice(SourceKind.Blocked,original,"请选择原版游戏目录，或含 Start-0712.cmd 的离线端目录。");
        }

        // Inspect only the launchers created by the offline installer. Never run a shortcut.
        static void Shortcuts(string desktop,Action<string> add) {
            if(String.IsNullOrEmpty(desktop) || !Directory.Exists(desktop))return;
            dynamic shell=null;
            try {
                foreach(var file in Directory.EnumerateFiles(desktop,Shortcut+"*.lnk")) {
                    if(!Regex.IsMatch(Path.GetFileName(file),"^"+Regex.Escape(Shortcut)+@"( \(\d+\))?\.lnk$",RegexOptions.IgnoreCase))continue;
                    dynamic link=null;
                    try {
                        if(shell==null)shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell",true));
                        link=shell.CreateShortcut(file);
                        string path=link.WorkingDirectory;
                        if(!String.IsNullOrWhiteSpace(path))add(path);
                    } catch(Exception) {}
                    finally {if(link!=null)Marshal.FinalReleaseComObject(link);}
                }
            } catch(Exception) {}
            finally {if(shell!=null)Marshal.FinalReleaseComObject(shell);}
        }
        static readonly string[] Games={"WWS0.7.12","World of Warships","World_of_Warships","WorldOfWarships","0.7.12客户端","战舰世界"};
        static void SteamLibraries(List<string> dirs) {
            // Only obtain the Steam install path and the local library locations.
            try {
                string path=Microsoft.Win32.Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam","SteamPath",null) as string;
                if(String.IsNullOrWhiteSpace(path))return;
                path=Full(path);
                if(new DriveInfo(Path.GetPathRoot(path)).DriveType!=DriveType.Fixed)return;
                dirs.Add(Path.Combine(path,@"steamapps\common"));
                string config=Path.Combine(path,@"steamapps\libraryfolders.vdf");
                if(!File.Exists(config)||new FileInfo(config).Length>1024*1024)return;
                foreach(var line in File.ReadLines(config)) {
                    var match=Regex.Match(line,@"^\s*""path""\s*""([^""]+)""",RegexOptions.IgnoreCase);
                    if(!match.Success)continue;
                    try {
                        string dir=Full(match.Groups[1].Value.Replace(@"\\",@"\"));
                        if(new DriveInfo(Path.GetPathRoot(dir)).DriveType==DriveType.Fixed)
                            dirs.Add(Path.Combine(dir,@"steamapps\common"));
                    } catch(Exception) {}
                }
            } catch(Exception) {}
        }
        internal static List<Choice> Find(string home,IEnumerable<string> desktops,IEnumerable<string> common) {
            var candidates=new Dictionary<string,Choice>(StringComparer.OrdinalIgnoreCase);
            var checkedDirs=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            Action<string> add=delegate(string path) {
                if(!String.IsNullOrEmpty(path)&&!candidates.ContainsKey(path))candidates.Add(path,OfflineChoice(path));
            };
            Action<string> offline=delegate(string path) {
                try {
                    string p=Full(path);
                    if(!checkedDirs.Add(p))return;
                    var d=new DriveInfo(Path.GetPathRoot(p));
                    if(d.DriveType!=DriveType.Fixed && d.DriveType!=DriveType.Removable)return;
                    if(File.Exists(Path.Combine(p,Marker)))add(p);
                } catch(Exception) {}
            };
            Action<string> stock=delegate(string dir) {
                try {
                    if(!Candidate(dir))return;
                    Choice found=Identify(dir);
                    if(found.Kind!=SourceKind.Stock||candidates.ContainsKey(found.Root))return;
                    candidates.Add(found.Root,found);
                    offline(Target(DefaultParent(found.Root)));
                } catch(Exception) {}
            };
            Action<string> probe=delegate(string path) {
                try {
                    if(String.IsNullOrEmpty(path)||!Directory.Exists(path))return;
                    offline(path);
                    offline(Target(path));
                    stock(path);
                    foreach(string name in Games)stock(Path.Combine(path,name));
                } catch(Exception) {}
            };
            try {
                var exact=Identify(home);
                if(exact.Kind!=SourceKind.Blocked && exact.Kind!=SourceKind.None) {
                    if(exact.Kind==SourceKind.Stock)stock(exact.Root);
                    else offline(exact.Root);
                }
                probe(home);
                probe(Path.GetDirectoryName(Full(home)));
            } catch(Exception) {}
            foreach(string desktop in desktops)Shortcuts(desktop,offline);
            foreach(string dir in common.Distinct(StringComparer.OrdinalIgnoreCase))probe(dir);
            return candidates.Values.OrderBy(x=>x.Kind).ThenBy(x=>x.Root,StringComparer.OrdinalIgnoreCase).ToList();
        }
        public static List<Choice> Detect(string home) {
            var dirs=new List<string>{Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData)};
            SteamLibraries(dirs);
            foreach(var drive in DriveInfo.GetDrives()) {
                try {
                    if(drive.DriveType!=DriveType.Fixed || !drive.IsReady)continue;
                    foreach(string sub in new[]{"","Games","Game","WWS",@"SteamLibrary\steamapps\common",@"Steam\steamapps\common",
                          @"Program Files (x86)\Steam\steamapps\common",@"Program Files\Steam\steamapps\common"})
                        dirs.Add(Path.Combine(drive.RootDirectory.FullName,sub));
                } catch(IOException) {} catch(UnauthorizedAccessException) {}
            }
            return Find(home,new[]{Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                  Environment.GetFolderPath(Environment.SpecialFolder.CommonDesktopDirectory)},dirs);
        }
    }
}
