// Private verification entry point; excluded from the release build.
using System;
using System.IO;
using System.Linq;
using System.Windows.Forms;
namespace Offline0712 {
    static class TestUpdate {
        [STAThread]
        public static int Run(string[] args) {
            try {
                if(args[0]=="detect"||args[0]=="identify"||args[0]=="discover") {
                    Console.OutputEncoding=new System.Text.UTF8Encoding(false);
                    Choice[] list=args[0]=="identify"?new[]{Install.Identify(args[1])}:args[0]=="discover"?
                      Install.Detect(args[1]).ToArray():Install.Find(args[1],new[]{args[2]},args.Skip(3)).ToArray();
                    foreach(var item in list)Console.WriteLine("{0}\t{1}",item.Kind,item.Root);
                    return 0;
                }
                string lab=Install.Full(args[2]);
                Install.Check(File.Exists(Path.Combine(lab,".run-install-tests"))&&
                      File.Exists(Path.Combine(lab,".test-rig-only")),"Not a private fixture");
                var job=new Install();
                string mode=args[0];
                job.Report=delegate(int n,string label){
                    if(mode=="cancel" && n>=42)job.Cancel=true;
                    if(mode=="partial" && n>=89)throw new IOException("TEST-ONLY stop after writes");
                    if(mode=="last" && n==100)throw new IOException("TEST-ONLY undo all writes");
                };
                try {
                    string result=job.Update(args[1],mode=="wrong"?Path.Combine(lab,"Desktop"):Install.Target(lab));
                    Install.Check(mode=="apply","Unexpected acceptance of "+mode);
                    Console.WriteLine("UPDATED "+Path.GetFileName(result));
                } catch(Exception e) {
                    bool rejected=(mode=="cancel" && e is OperationCanceledException)
                        || ((mode=="partial"||mode=="last") && e.Message.Contains("TEST-ONLY"))
                        || (mode=="wrong"&&e.Message.Contains("请选择"))
                        || (mode=="duplicate"&&e.Message.Contains("无需重复更新"))
                        || (mode=="damaged"&&e.Message.Contains("校验失败"))
                        || (mode=="modified"&&e.Message.Contains("不一致"))
                        || (mode=="occupied"&&e.Message.Contains("目标文件已存在"))
                        || (mode=="busy"&&e.Message.Contains("先退出"));
                    if(!rejected)throw;
                    Console.WriteLine("REJECTED "+mode);
                }
                Install.Check(!Directory.EnumerateDirectories(lab,".w71-*").Any(),"Temporary folder left behind");
                return 0;
            } catch(Exception e) { Console.Error.WriteLine(e.ToString());return 1; }
        }
    }
}
