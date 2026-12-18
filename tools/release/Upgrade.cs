// The installer and the upgrade share the same verified payload and patch decoder.
using System;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;

namespace Offline0712 {
    sealed partial class Install {
        const string ControlInfo="server/state/native-rts-controls-installed.json";
        const string Running="请先退出此目录中的游戏和本地服务，再重新更新。";
        const string LockName=".offline-0712.update";
        public static string UpdateTarget(string path) {
            string root=Full(path);
            if(!Own(root) && Own(Target(root))) root=Target(root);
            Check(Own(root) && File.Exists(Under(root,Client+Exe)), "请选择 12 月 14 日版离线端目录，里面应有 Start-0712.cmd。");
            Check(root.Length<=BuildInfo.MaxRoot,"安装目录路径过长。请改用较短的原安装目录。");
            Check((File.GetAttributes(root)&FileAttributes.ReparsePoint)==0,"请直接选择原始安装目录。");
            string stamp=CheckedPath(root,Marker);
            string[] lines=File.ReadAllLines(stamp,Utf8);
            Check(lines.Length==2 && lines[0]=="Offline0712","离线端版本记录不完整。");
            Check(!CurrentVersion(lines[1]),"当前目录已经是 12 月 16 日版，无需重复更新。");
            Check(lines[1]==BuildInfo.Previous,"本程序只适用于 2026 年 12 月 14 日发布的离线端。");
            return root;
        }

        static string CheckedPath(string root,string rel) {
            string path=Under(root,rel);
            Check(path.Length<=248,"路径过长，请将离线端移至更短的位置。");
            string current=root;
            foreach(var part in rel.Replace('\\','/').Split('/')) {
                Check(part.Length!=0 && part!="." && part!="..","更新清单含无效路径。");
                current=Path.Combine(current,part);
                if(File.Exists(current)||Directory.Exists(current))
                    Check((File.GetAttributes(current)&FileAttributes.ReparsePoint)==0,
                          "为保护原版和个人文件，无法更新重定向路径。\n"+rel);
            }
            return path;
        }
        static void CheckIdle(string root) {
            foreach(string exe in new[]{"WorldOfWarships","wws-local-server","python"}) {
                foreach(Process p in Process.GetProcessesByName(exe))using(p) {
                    string path=null;
                    try { path=p.MainModule.FileName; }
                    catch(InvalidOperationException) { continue; }
                    catch(System.ComponentModel.Win32Exception) { continue; }
                    Check(!path.StartsWith(root+"\\",IgnoreCase),Running);
                }
            }
        }
        static string FileSum(string path) {
            using(var s=File.OpenRead(path))
            using(var sha=new SHA256CryptoServiceProvider())return Hex(sha.ComputeHash(s));
        }
        static string[][] Table(ZipArchive zip,string name) {
            return Utf8.GetString(Content(zip,"_meta/"+name+".tsv")).Split(
                new[]{'\n'},StringSplitOptions.RemoveEmptyEntries).Select(l=>l.Split('\t')).ToArray();
        }
        sealed class Change {
            public string Relative,Target,Prepared,Original,Before,After;
        }
        static void CheckPrior(Change item) {
            if(item.Before=="-")Check(!File.Exists(item.Target)&&!Directory.Exists(item.Target),
                "目标文件已存在，未覆盖。\n"+item.Relative);
            else Check(File.Exists(item.Target) && FileSum(item.Target)==item.Before,
                "文件与 12 月 14 日原版不一致，请先恢复此文件。\n"+item.Relative);
        }
        static void Restore(List<Change> applied,string backup) {
            List<string> failed=new List<string>();
            for(int n=applied.Count-1;n>=0;n--) {
                var item=applied[n];
                try {
                    Check(File.Exists(item.Target) && FileSum(item.Target)==item.After,"目标已变化。");
                    if(item.Before=="-")File.Move(item.Target,item.Prepared);
                    else File.Replace(item.Original,item.Target,null,true);
                    CheckPrior(item);
                } catch(Exception) { failed.Add(item.Relative); }
            }
            if(failed.Count>0)throw new IOException("少数文件未能自动恢复。请保留备份目录并暂停启动。\n"+
                backup+"\n"+String.Join("\n",failed.Take(3)));
        }
        public string Update(string file,string input) {
            string target=UpdateTarget(input);
            CheckIdle(target);
            string parent=Directory.GetParent(target).FullName;
            string token=Guid.NewGuid().ToString("N").Substring(0,8);
            string stage=Under(parent,".w71-"+token+"16");
            string backup=Under(parent,"W71-14-"+token);
            bool created=false;
            var pending=new List<Change>();
            var applied=new List<Change>();
            Check(new DriveInfo(Path.GetPathRoot(target)).AvailableFreeSpace>350L*1024*1024,
                "可用空间不足。请预留至少 350 MB。");
            string lockPath=CheckedPath(target,LockName);
            // Never overwrite an existing file, even one named like the operation lock.
            using(var guard=new FileStream(lockPath,FileMode.CreateNew,FileAccess.Write,FileShare.None,4096,FileOptions.DeleteOnClose)) {
                try {
                    UpdateTarget(target);
                    using(var payload=new Payload(file)) {
                        VerifyPayload(payload);
                        using(var zip=new ZipArchive(payload,ZipArchiveMode.Read,true)) {
                            var rows=Table(zip,"upgrade");
                            var prior=Table(zip,"previous").ToDictionary(r=>r[0],r=>r[1],StringComparer.OrdinalIgnoreCase);
                            Check(rows.Length==BuildInfo.Changes && prior.Count==rows.Length &&
                                rows.Count(r=>r[0]=="P")==BuildInfo.ChangesDelta && rows.Select(r=>r[1]).Distinct(StringComparer.OrdinalIgnoreCase).Count()==rows.Length,
                                "更新文件清单不完整。");
                            Check(CreateDirectory(stage,IntPtr.Zero),"无法创建临时目录。请确认原安装位置可写。");
                            created=true;
                            for(int i=0;i<rows.Length;i++) {
                                Step(12+i*62/rows.Length,"正在核对旧版并准备更新文件");
                                var r=rows[i];
                                string rel=r[1];
                                Check((rel=="Start-0712.ps1" || rel=="离线端说明.txt" || rel.StartsWith("server/",StringComparison.Ordinal)) &&
                                    !new[]{"/saves/","/state/","/network-sessions/","/profile/","/res_packages/","preferences.xml","/res/","/idx/"}.Any(rel.ToLowerInvariant().Contains),
                                    "更新范围不正确。");
                                var item=new Change{Relative=rel,Target=CheckedPath(target,rel),
                                    Prepared=Under(stage,rel),Original=Under(backup,rel),Before=prior[rel],After=r[3]};
                                // A previous power loss can leave fully committed files. Keep
                                // those that already match and only process remaining entries.
                                if(File.Exists(item.Target) && FileSum(item.Target)==item.After)continue;
                                CheckPrior(item);
                                if(r[0]=="A")Save(stage,r,Content(zip,rel));
                                else {
                                    Check(r[0]=="P" && r[5].StartsWith(Client,StringComparison.Ordinal),"未知更新类型。");
                                    CheckedPath(target,r[5]);
                                    ApplyDelta(zip,target,stage,r);
                                }
                                pending.Add(item);
                            }
                            WriteMetadata(zip,stage,target);
                            foreach(string rel in new[]{ControlInfo,Marker}) {
                                string dest=CheckedPath(target,rel), next=Under(stage,rel);
                                Check(File.Exists(dest),"离线端缺少安装记录，请检查安装目录。\n"+rel);
                                if(FileSum(dest)==FileSum(next))continue;
                                pending.Add(new Change{Relative=rel,Target=dest,Prepared=next,Original=Under(backup,rel),
                                    Before=FileSum(dest),After=FileSum(next)});
                            }
                        }
                    }
                    Check(pending.Count>0 && pending.Last().Relative==Marker,"安装记录已改变，请重新打开更新程序。");
                    Step(75,"正在确认文件和安装位置");
                    CheckIdle(target);
                    UpdateTarget(target);
                    foreach(var item in pending)CheckPrior(item);
                    Step(77,"正在准备旧版文件备份");
                    Committing=true;
                    if(Cancel)throw new OperationCanceledException(StopText);
                    Check(CreateDirectory(backup,IntPtr.Zero),"无法创建备份目录。请检查父目录写入权限。");
                    try {
                        File.WriteAllLines(Under(backup,"更新前文件.tsv"),pending.Select(x=>x.Before+"\t"+x.After+"\t"+x.Relative),Utf8);
                        for(int i=0;i<pending.Count;i++) {
                            var item=pending[i];
                            Step(78+i*20/pending.Count,"正在替换文件并备份旧版");
                            // Creating all data first leaves only short, same-volume renames
                            // here. Install identity is the final write.
                            CheckedPath(target,item.Relative);
                            CheckPrior(item);
                            if(item.Before=="-") {
                                Directory.CreateDirectory(Path.GetDirectoryName(item.Target));
                                File.Move(item.Prepared,item.Target);
                            } else {
                                Directory.CreateDirectory(Path.GetDirectoryName(item.Original));
                                File.Replace(item.Prepared,item.Target,item.Original,true);
                            }
                            applied.Add(item);
                            Check(FileSum(item.Target)==item.After,"写入后校验失败。\n"+item.Relative);
                        }
                        Step(100,"更新完成");
                    } catch {
                        Restore(applied,backup);
                        throw;
                    }
                    return backup;
                } finally {
                    if(created)Rollback(parent,stage);
                }
            }
        }
    }
}
