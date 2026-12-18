using System;
using System.Linq;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.ComponentModel;
using System.Diagnostics;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Security.Cryptography;
using System.Threading;

namespace Offline0712 {
    // Give ZipArchive a relative, bounded view of the payload. No intermediate installer extraction.
    sealed class Payload : Stream {
        readonly FileStream source;
        readonly long offset;
        public Payload(string filename) {
            source = new FileStream(filename,FileMode.Open,FileAccess.Read,FileShare.Read,131072);
            offset = source.Length - BuildInfo.Length;
            if (offset < 1024) { source.Dispose(); throw new InvalidDataException("安装包不完整，请重新获取。"); }
            source.Position = offset;
        }
        public override long Length { get { return BuildInfo.Length; } }
        public override long Position {
            get { return source.Position - offset; }
            set {
                if (value < 0 || value > Length) throw new InvalidDataException("安装包数据越界。");
                source.Position = offset + value;
            }
        }
        public override long Seek(long n,SeekOrigin mode) {
            Position = checked(n + (mode == SeekOrigin.Current ? Position : mode == SeekOrigin.End ? Length : 0));
            return Position;
        }
        public override int Read(byte[] destination,int pos,int count) {
            return source.Read(destination,pos,(int)Math.Min(count,Length - Position));
        }
        public override bool CanRead { get { return true; } }
        public override bool CanWrite { get { return false; } }
        public override bool CanSeek { get { return true; } }
        public override void Flush() {}
        public override void SetLength(long n) { throw new NotSupportedException(); }
        public override void Write(byte[] a,int p,int n) { throw new NotSupportedException(); }
        protected override void Dispose(bool disposing) { if(disposing) source.Dispose(); base.Dispose(disposing); }
    }

    sealed class InstallResult {
        public string Target;
        public string Backup;
        public string Link;
        public string Warning;
    }

    sealed partial class Install {
        public const string Folder = "WWS-Offline-0712";
        public const string Exe = @"bin\1219756\WorldOfWarships.exe";
        public const string Scripts = "bin/1219756/res/scripts.zip";
        public const string Overlay = "server/client/bin/1219756/res_mods/0.7.12.0/scripts.zip";
        public const string Shortcut = "战舰世界 0.7.12 离线端";
        public const string Client = "server/client/";
        public const string Marker = ".offline-0712";
        const string StopText = "已取消安装。";
        static readonly StringComparison IgnoreCase = StringComparison.OrdinalIgnoreCase;
        static readonly UTF8Encoding Utf8 = new UTF8Encoding(false,true);
        public volatile bool Cancel;
        public volatile bool Committing;
        public Action<int,string> Report;
        int progress=-1;
        readonly byte[] buffer=new byte[262144];

        [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)]
        static extern bool CreateHardLink(string link,string path,IntPtr attributes);
        [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)]
        static extern bool CreateDirectory(string path,IntPtr unused);

        public static void Check(bool ok, string error) { if (!ok) throw new InvalidDataException(error); }
        public static string Full(string s) {
            Check(!String.IsNullOrWhiteSpace(s),"请先选择游戏本体目录。");
            s=s.Trim().Trim('"').Trim();
            Check(s.Length>=3 && s[1]==':' && (s[2]=='\\'||s[2]=='/'),"请选择本地磁盘上的完整路径。");
            string full=Path.GetFullPath(s);
            return full.Length>3 ? full.TrimEnd('\\') : full;
        }
        public static string Under(string dir,string rel) {
            Check(!String.IsNullOrEmpty(rel) && !Path.IsPathRooted(rel) && rel.IndexOf(':')<0,"安装清单中的路径无效。");
            string prefix=Path.GetFullPath(dir).TrimEnd('\\')+"\\";
            string path=Path.GetFullPath(Path.Combine(prefix,rel.Replace('/','\\')));
            Check(path.StartsWith(prefix,IgnoreCase) && path.Length>prefix.Length,"安装清单路径超出目录。");
            return path;
        }
        public static bool Candidate(string folder) {
            return File.Exists(Path.Combine(folder,Exe)) &&
                   Directory.Exists(Path.Combine(folder,"res_packages")) &&
                   File.Exists(Path.Combine(folder,"steam_api.dll"));
        }
        public static string Normalize(string input) {
            string root=Full(input);
            if (File.Exists(root)) root=Path.GetDirectoryName(root);
            if (Candidate(root)) return root;
            foreach(string sub in new[]{"client",@"server\client","World_of_Warships","World of Warships","WWS0.7.12"}) {
                string x=Path.Combine(root,sub);
                if (Candidate(x)) return x;
            }
            for (int i=0;i<2;i++) {
                DirectoryInfo p=Directory.GetParent(root);
                if(p==null)break;
                root=p.FullName;
                if(Candidate(root)) return root;
            }
            return Full(input);
        }
        public static string DefaultParent(string root) {
            DirectoryInfo p=Directory.GetParent(root);
            string drive=Path.GetPathRoot(root);
            string parent=p!=null ? p.FullName : drive;
            foreach (Environment.SpecialFolder folder in new[]{Environment.SpecialFolder.ProgramFiles,Environment.SpecialFolder.ProgramFilesX86,Environment.SpecialFolder.Windows}) {
                string loc=Environment.GetFolderPath(folder);
                if(!String.IsNullOrEmpty(loc) && (parent+"\\").StartsWith(loc+"\\",IgnoreCase)){
                    string app=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                    parent=drive.Equals(Path.GetPathRoot(app),IgnoreCase) ? app : drive;
                }
            }
            if(Path.Combine(parent,Folder).Length>BuildInfo.MaxRoot)parent=drive;
            return parent;
        }
        public static string Target(string parent) {
            return Path.Combine(Full(parent),Folder);
        }
        public static bool Own(string target) {
            return File.Exists(Path.Combine(target,Marker)) && File.Exists(Path.Combine(target,"Start-0712.cmd"));
        }
        public static string ValidateTarget(string root,string parent) {
            string target=Target(parent);
            Check(Directory.Exists(parent),"安装位置不存在，请重新选择。");
            Check(Path.GetPathRoot(root).Equals(Path.GetPathRoot(parent),IgnoreCase),"请选择与游戏本体同一磁盘上的安装位置。");
            Check(root.Length==3 || !(target+"\\").StartsWith(root+"\\",IgnoreCase),"请将离线端安装在原版游戏目录之外。");
            Check(!Directory.Exists(target) && !File.Exists(target),Own(target) ? "此位置已安装离线端，原有存档已保留。可更改安装位置。" :
                "安装位置已被占用。为保护已有文件，请更改安装位置。");
            Check(target.Length<=BuildInfo.MaxRoot,"安装路径过长，请选更短的目录，例如游戏所在磁盘的根目录。");
            Check(target.IndexOfAny(new[]{'%','!','[',']'})==-1,"请更改安装位置，避免路径中包含 % ! [ ]。");
            Check(Encoding.Default.GetString(Encoding.Default.GetBytes(target))==target,"旧版客户端无法识别该路径，请选择英文安装目录。");
            return target;
        }
        static string Hex(byte[] bytes) { return BitConverter.ToString(bytes).Replace("-","").ToLowerInvariant(); }
        static string Hash(byte[] bytes) { using(var h=new SHA256CryptoServiceProvider()) return Hex(h.ComputeHash(bytes)); }
        void Step(int pct,string info) {
            if(Cancel && !Committing) throw new OperationCanceledException(StopText);
            if(pct==progress)return;
            progress=pct;
            if(Report!=null)Report(pct,info);
        }
        void VerifyPayload(Stream input) {
            Step(1,"正在校验安装包");
            using(var h=new SHA256CryptoServiceProvider()) {
                int n;
                while((n=input.Read(buffer,0,buffer.Length))>0) {
                    h.TransformBlock(buffer,0,n,null,0);
                    Step(1+(int)(input.Position*10/input.Length),"正在校验安装包");
                }
                h.TransformFinalBlock(buffer,0,0);
                Check(Hex(h.Hash)==BuildInfo.Hash,"安装包校验失败。文件可能不完整，请重新获取。");
            }
            input.Position=0;
        }
        static byte[] Read(Stream stream,int size) {
            Check(size>=0 && size<=128*1024*1024,"资源大小超出安装上限。");
            byte[] data=new byte[size];
            int at=0,got;
            while(at<size && (got=stream.Read(data,at,size-at))>0) at+=got;
            Check(at==size,"文件不完整，请核对本体或安装包。");
            return data;
        }
        static byte[] Content(ZipArchive z,string name) {
            ZipArchiveEntry entry=z.GetEntry(name);
            Check(entry!=null,"安装包缺少文件 "+name);
            using(Stream stream=entry.Open())return Read(stream,checked((int)entry.Length));
        }
        static byte[] Part(string path,long offset,int size) {
            using(var f=File.OpenRead(path)) {
                Check(offset>=0 && offset<=f.Length-size,"原版文件长度不符。");
                f.Position=offset;
                return Read(f,size);
            }
        }
        static FileStream NewFile(string path) {
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            return new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None,65536);
        }
        static void Write(string path,byte[] bytes) {
            using(FileStream stream=NewFile(path))stream.Write(bytes,0,bytes.Length);
        }
        static void Save(string stage,string[] row,byte[] bytes) {
            Check(bytes.LongLength==long.Parse(row[2]) && Hash(bytes)==row[3],"文件校验未通过 "+row[1]);
            Write(Under(stage,row[1]),bytes);
        }
        void CopyOriginal(string input,string target,string[] row) {
            if (row[3]=="-") {
                Check(row[1].StartsWith("res_packages/",IgnoreCase) && row[1].EndsWith(".pkg",IgnoreCase),"未知资源类型。");
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                if(!CreateHardLink(target,input,IntPtr.Zero)) {
                    int code=Marshal.GetLastWin32Error();
                    throw new IOException("无法复用本体资源，请检查同盘 NTFS 和写入权限。"+new Win32Exception(code).Message);
                }
                return;
            }
            using(var source=File.OpenRead(input))
            using(var output=row[1]==Scripts ? null : NewFile(target))
            using(var h=new SHA256CryptoServiceProvider()) {
                int n;
                while((n=source.Read(buffer,0,buffer.Length))>0) {
                    if(Cancel)throw new OperationCanceledException(StopText);
                    if(output!=null)output.Write(buffer,0,n);
                    h.TransformBlock(buffer,0,n,null,0);
                }
                h.TransformFinalBlock(buffer,0,0);
                Check(Hex(h.Hash)==row[3],"本体文件与原版 1219756 不符，请使用干净客户端。\n"+row[1]);
            }
        }
        static byte[] Patch(byte[] prior,byte[] diff,int outputSize) {
            Check(outputSize>=0 && outputSize<=128*1024*1024,"补丁长度无效。");
            byte[] output=new byte[outputSize];
            using(var input=new BinaryReader(new MemoryStream(diff,false))) {
                Check(input.ReadUInt32()==0x31584457,"差分补丁格式不支持。");
                int at=0;
                for(;;) {
                    int op=input.ReadInt32();
                    if(op==0)break;
                    int n=Math.Abs(op);
                    Check(n<=output.Length-at,"差分补丁超出文件范围。");
                    if(op<0) {
                        Check(input.Read(output,at,n)==n,"差分补丁不完整。");
                    } else {
                        int from=input.ReadInt32();
                        Check(from>=0 && from<=prior.Length-n,"原始文件不符。");
                        Buffer.BlockCopy(prior,from,output,at,n);
                    }
                    at+=n;
                }
                Check(at==output.Length && input.BaseStream.Position==diff.Length,"差分补丁长度不符。");
            }
            return output;
        }
        static void ApplyDelta(ZipArchive z,string root,string stage,string[] row) {
            Check(row.Length==9 || row.Length==10,"本机资源差异清单不完整。");
            var prior=Part(Under(root,row[5]),long.Parse(row[6]),int.Parse(row[7]));
            if(row.Length==10) {
                int decoded=int.Parse(row[9]);
                Check(decoded>0 && decoded<=16777216,"涂装资源长度超出范围。");
                using(var deflate=new DeflateStream(new MemoryStream(prior,false),CompressionMode.Decompress)) {
                    prior=Read(deflate,decoded);
                    Check(deflate.ReadByte()==-1,"涂装原文件长度不符。");
                }
            }
            Check(Hash(prior)==row[8],"原文件已修改，需要原版 0.7.12.1219756。\n"+row[5]);
            Save(stage,row,Patch(prior,Content(z,row[4]),int.Parse(row[2])));
        }
        static void Section(string stage,string[] row) {
            byte[] bytes=Part(Under(stage,row[4]),long.Parse(row[5]),int.Parse(row[6]));
            if(row[7]=="5") {
                using(var deflate=new DeflateStream(new MemoryStream(bytes,false),CompressionMode.Decompress))
                    bytes=Read(deflate,int.Parse(row[8]));
            } else Check(row[7]=="0","无法读取本机资源。");
            int start=int.Parse(row[9]), size=int.Parse(row[2]);
            Check(start>=0 && size<=bytes.Length-start && bytes.Length==int.Parse(row[8]),"本机资源长度不符合预期。");
            if(start!=0 || size!=bytes.Length) {
                byte[] part=new byte[size];
                Buffer.BlockCopy(bytes,start,part,0,size);
                bytes=part;
            }
            Save(stage,row,bytes);
        }


        static void Preflight(string root,string parent,string[][] originals) {
            Check(Candidate(root),"请选中包含 bin 和 res_packages 的原版 0.7.12 游戏目录。");
            Check(StockVersion(root),"游戏版本不匹配。需要 0.7.12.1219756 原版客户端。");
            var disk=new DriveInfo(Path.GetPathRoot(parent));
            Check(disk.DriveFormat.Equals("NTFS",IgnoreCase) && (disk.DriveType==DriveType.Fixed||disk.DriveType==DriveType.Removable),"请选择本地 NTFS 磁盘。");
            Check(disk.AvailableFreeSpace>=3L*1024*1024*1024,"空间不足。请在本体所在盘预留至少 3 GB 空间。");
            foreach(var row in originals) {
                FileInfo file=new FileInfo(Under(root,row[1]));
                Check(file.Exists,"本体缺少文件，请核对游戏版本和目录。\n"+row[1]);
                Check((file.Attributes&FileAttributes.ReparsePoint)==0,"请使用本机完整客户端。\n"+row[1]);
                Check(file.Length==long.Parse(row[2]),"本体文件大小与原版不符。\n"+row[1]);
                if(row[3]=="-")Check(!file.IsReadOnly,"请使用可写目录下的本体资源包。\n"+row[1]);
            }
        }

        static string Link(string folder,string desktop) {
            Check(Directory.Exists(desktop),"桌面目录不可用。");
            string tmp=Path.Combine(desktop,".w71-"+Guid.NewGuid().ToString("N")+".lnk");
            dynamic shell=null,shortcut=null;
            try {
                shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell",true));
                shortcut=shell.CreateShortcut(tmp);
                shortcut.WorkingDirectory=folder;
                shortcut.Description="启动本地离线端  |  作者 蟑螂锅锅  |  完全免费";
                shortcut.IconLocation=Under(folder,Client+Exe)+",0";
                string host=Path.Combine(Environment.SystemDirectory,"wscript.exe");
                if(File.Exists(host)) {
                    shortcut.TargetPath=host;
                    shortcut.Arguments="\""+Under(folder,"Start-0712.vbs")+"\"";
                } else shortcut.TargetPath=Under(folder,"Start-0712.cmd");
                shortcut.Save();
                for(int i=1;i<=100;i++) {
                    string dest=Path.Combine(desktop,Shortcut+(i==1?"":" ("+i+")")+".lnk");
                    if(File.Exists(dest)||Directory.Exists(dest)) continue;
                    File.Move(tmp,dest);
                    return dest;
                }
                throw new IOException("桌面已有多个同名快捷方式。");
            } finally {
                if(shortcut!=null)Marshal.FinalReleaseComObject(shortcut);
                if(shell!=null)Marshal.FinalReleaseComObject(shell);
                if(File.Exists(tmp))File.Delete(tmp);
            }
        }
        static void Rollback(string parent,string dir) {
            string name=Path.GetFileName(dir);
            Check(Regex.IsMatch(name,@"^\.w71-[a-f0-9]{10}$") && Under(parent,name).Equals(dir,IgnoreCase),"临时目录校验失败。");
            if(!Directory.Exists(dir))return;
            var queue=new Stack<string>();
            queue.Push(dir);
            while(queue.Count>0) {
                string current=queue.Pop();
                Check((File.GetAttributes(current)&FileAttributes.ReparsePoint)==0,"临时目录中存在重定向路径。");
                foreach(string f in Directory.EnumerateDirectories(current))queue.Push(f);
            }
            Directory.Delete(dir,true);
        }
        static void WriteMetadata(ZipArchive z,string stage,string target) {
            foreach(string rel in new[]{"server/state","server/saves","server/network-sessions",Client+"bin/1219756/profile",Client+"bin/1219756/screenshot"})
                Directory.CreateDirectory(Under(stage,rel));
            var path=Under(target,Overlay);
            var metadata=Utf8.GetString(Content(z,"_meta/overlay.json")).Trim();
            Check(metadata.StartsWith("{") && metadata.Contains("scripts/GameParams.pyc") &&
                metadata.Contains("scripts/md4b64024/Features.pyc"),"离线配置不完整。");
            string escaped=String.Concat(path.Select(c=>c>=127 ? "\\u"+((int)c).ToString("x4") : c=='\\' ? "\\\\" : c.ToString()));
            string json="{\"path\":\""+escaped+"\","+metadata.Substring(1);
            Write(Under(stage,"server/state/native-rts-controls-installed.json"),Utf8.GetBytes(json));
            Write(Under(stage,Marker),Utf8.GetBytes("Offline0712\r\n"+BuildInfo.Hash+"\r\n"));
        }
        public InstallResult Run(string file,string input,string destinationParent,string desktop) {
            string root=Normalize(input);
            string parent=Full(destinationParent);
            string target=ValidateTarget(root,parent);
            string stage=Under(parent,".w71-"+Guid.NewGuid().ToString("N").Substring(0,10));
            bool ownStage=false;
            var result=new InstallResult{Target=target};
            try {
                using(var payload=new Payload(file)) {
                    VerifyPayload(payload);
                    using(var z=new ZipArchive(payload,ZipArchiveMode.Read,true)) {
                        Step(12,"正在检查原版客户端");
                        var manifest=Utf8.GetString(Content(z,"_meta/manifest.tsv")).Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries).Select(x=>x.Split('\t')).ToArray();
                        string[][] originals=manifest.Where(r=>r[0]=="B").ToArray();
                        string[][] added=manifest.Where(r=>r[0]=="A").ToArray();
                        string[][] diffs=manifest.Where(r=>r[0]=="P").ToArray();
                        string[][] sections=manifest.Where(r=>r[0]=="S").ToArray();
                        Check(originals.Length==BuildInfo.Stock && added.Length==BuildInfo.Files &&
                              diffs.Length==BuildInfo.Deltas && sections.Length==BuildInfo.Sections &&
                              manifest.Length==originals.Length+added.Length+diffs.Length+sections.Length,"安装清单不完整。");
                        Preflight(root,parent,originals);
                        Step(13,"正在准备独立目录");
                        if(!CreateDirectory(stage,IntPtr.Zero))throw new IOException("无法创建独立目录。请更改为同一磁盘的可写位置。"+new Win32Exception(Marshal.GetLastWin32Error()).Message);
                        ownStage=true;
                        long done=0,total=originals.Where(r=>r[3]!="-").Sum(r=>long.Parse(r[2]));
                        foreach(var row in originals) {
                            Step(14+(int)(done*20/total),"正在校验并复用本机游戏文件");
                            CopyOriginal(Under(root,row[1]),Under(stage,Client+row[1]),row);
                            if(row[3]!="-") done+=long.Parse(row[2]);
                        }
                        done=0;
                        total=added.Sum(r=>long.Parse(r[2]));
                        foreach(var row in added) {
                            Step(35+(int)(done*51/total),"正在安装离线服务与舰船资源");
                            Save(stage,row,Content(z,row[1]));
                            done+=long.Parse(row[2]);
                        }
                        for(int i=0;i<diffs.Length;i++) {
                            Step(86+7*i/diffs.Length,"正在应用界面和本地化补丁");
                            ApplyDelta(z,root,stage,diffs[i]);
                        }
                        for(int i=0;i<sections.Length;i++) {
                            Step(93+5*i/sections.Length,"正在核对本机资源");
                            Section(stage,sections[i]);
                        }
                        WriteMetadata(z,stage,target);
                    }
                }
                Step(98,"正在完成安装");
                Committing=true;
                if(Cancel) throw new OperationCanceledException(StopText);
                Directory.Move(stage,target);
                ownStage=false;
                Step(99,"正在创建桌面快捷方式");
                try { result.Link=Link(target,desktop); }
                catch(Exception e) { result.Warning="快捷方式创建失败。可从安装目录运行 Start-0712.cmd。\n"+e.Message; }
                Step(100,"安装完成");
                return result;
            } catch(Exception e) {
                if(ownStage) {
                    try { Rollback(parent,stage); }
                    catch(Exception cleanup) {
                        throw new IOException(e.Message+"\n临时目录未能清理，请检查 "+stage+"\n"+cleanup.Message,e);
                    }
                }
                throw;
            }
        }
    }
}
