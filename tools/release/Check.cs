using System;
using System.IO;
using System.Threading;
using System.Windows.Forms;
using System.Diagnostics;
using System.Collections.Generic;
using System.Linq;
namespace Offline0712 {
    // Compiled as a separate QA executable only. No unattended installation entry point is shipped.
    class CheckPackage {
        [STAThread]
        public static int Main(string[] args) {
            try {
                if(args.Length==0)throw new ArgumentException("Expected test action");
                string action=args[0];
                if(action=="upgrade")return TestUpdate.Run(args.Skip(1).ToArray());
#if GRAPHICS
                if(action=="render") {
                    Program.Setup();
                    foreach(int scale in new[]{100,125,150,200}) {
                        using(var window=new InstallerForm(scale)) {
                            window.Render(args[1],scale);
                        }
                    }
                    return 0;
                }
#endif
                string file=args[1],source=args[2],dir=Install.Full(args[3]);
                Install.Check(File.Exists(Path.Combine(dir,".run-install-tests")),"Expected a private test folder");
                string desktop=Install.Under(dir,"Desktop");
                Directory.CreateDirectory(desktop);
                string target=Install.Target(dir);
                var job=new Install();
                int last=-10;
                job.Report=delegate(int pct,string label){
                    if(pct>=last+10 || pct>=98){Console.WriteLine("{0}%  {1}",pct,label);last=pct;}
                    if(action=="cancel" && pct>=49) job.Cancel=true;
                };
                var sw=Stopwatch.StartNew();
                InstallResult result=null;
                try { result=job.Run(file,source,dir,desktop); }
                catch(OperationCanceledException) {
                    if(action!="cancel") throw;
                    Install.Check(!Directory.Exists(target) && !Directory.GetDirectories(dir,".w71-*").Any(),"Partial install");
                    Console.WriteLine("CANCEL OK, no remaining stages");
                    return 0;
                }
                catch(InvalidDataException e) {
                    if(action=="duplicate" && e.Message.Contains("已安装离线端")) {Console.WriteLine("EXISTING INSTALL PROTECTED");return 0;}
                    if(action=="occupied" && e.Message.Contains("已被占用")) {Console.WriteLine("UNRELATED FOLDER PROTECTED");return 0;}
                    if(action=="damage" && e.Message.Contains("安装包校验失败")) {Console.WriteLine("CORRUPT INSTALLER REJECTED");return 0;}
                    if(action=="wrong" && e.Message.Contains("原版")) {Console.WriteLine("WRONG SOURCE REJECTED");return 0;}
                    if(action=="badstock" && e.Message.Contains("原版 1219756") && !Directory.GetDirectories(dir,".w71-*").Any()) {Console.WriteLine("MODIFIED SOURCE REJECTED, ROLLBACK OK");return 0;}
                    throw;
                }
                Install.Check(action=="install","Expected rejection for "+action);
                Install.Check(result.Warning==null && result.Target==target && File.Exists(result.Link),result.Warning??"Installation failed");
                Install.Check(Install.Own(target),"Install marker missing");
                Console.WriteLine("INSTALL OK  {0}  {1:0.0}s",result.Link,sw.Elapsed.TotalSeconds);
                return 0;
            } catch(Exception e) { Console.Error.WriteLine(e.ToString());return 1; }
        }
    }
}
