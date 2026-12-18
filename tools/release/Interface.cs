using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Reflection;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using System.Linq;

namespace Offline0712 {
    static class Program {
        public static void Setup() {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
        }
        [STAThread]
        public static void Main() {
            try {
                Setup();
                Application.Run(new InstallerForm(0));
            } catch(Exception e) {
                MessageBox.Show("无法打开安装器，请核对安装包和系统环境。\n"+e.Message,"战舰世界 0.7.12 离线端",MessageBoxButtons.OK,MessageBoxIcon.Error);
            }
        }
    }

    sealed class ActionButton : Button {
        readonly bool primary;
        readonly bool link;
        bool over,down;
        public ActionButton(bool bold,bool plain) {
            primary=bold;
            link=plain;
            SetStyle(ControlStyles.UserPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.AllPaintingInWmPaint,true);
            Cursor=Cursors.Hand;
            TabStop=true;
            FlatStyle=FlatStyle.Flat;
            FlatAppearance.BorderSize=0;
            UseVisualStyleBackColor=false;
            BackColor=InstallerForm.Rgb(0x0e2030);
        }
        protected override void OnMouseDown(MouseEventArgs e) { down=true;Invalidate();base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { down=false;Invalidate();base.OnMouseUp(e); }
        protected override void OnMouseEnter(EventArgs e) { over=true;Invalidate();base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { over=false;down=false;Invalidate();base.OnMouseLeave(e); }
        protected override void OnPaint(PaintEventArgs e) {
            var rect=ClientRectangle;
            var g=e.Graphics;
            var border=InstallerForm.Rgb(Enabled?(over?0x5dd2c9:0x345565):0x29404e);
            Color bg=InstallerForm.Rgb(!Enabled?0x213948:primary?(down?0x1ab29f:over?0x68f1da:0x43dec6):(down?0x163442:over?0x204454:0x193444));
            Color text=InstallerForm.Rgb(!Enabled?0x88a2ae:primary?0x072a31:link?(over?0xb4fff4:0x5adac8):0xe2f2f6);
            g.Clear(link ? Parent.BackColor : bg);
            if(!link && !primary)using(var pen=new Pen(border))g.DrawRectangle(pen,0,0,rect.Width-1,rect.Height-1);
            if(Focused && ShowFocusCues) ControlPaint.DrawFocusRectangle(g,Rectangle.Inflate(rect,-4,-4),text,bg);
            TextRenderer.DrawText(g,Text,Font,rect,text,TextFormatFlags.SingleLine|TextFormatFlags.NoPrefix|
                TextFormatFlags.NoPadding|TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter);
        }
    }

    sealed class InstallerForm : Form {
        const int W=760,H=526;
        readonly float k;
        readonly Bitmap banner;
        readonly TextBox source;
        readonly ActionButton browse,location,go,switchDir;
        readonly ContextMenuStrip choices=new ContextMenuStrip();
        SourceKind mode=SourceKind.None;
        bool searching;
        bool Upgrading {get{return mode==SourceKind.Upgrade;}}
        bool Current {get{return mode==SourceKind.Current;}}
        readonly ToolTip tips=new ToolTip();
        readonly Label fee,byline;
        readonly bool preview;
        Install job;
        bool busy,done,cancelling;
        string parent="",stock="",target="",note="",extra="",phase="";
        int percent=0;
        InstallResult result;
        static readonly Color Fill=Rgb(0x0e2030),Input=Rgb(0x091a29),Notice=Rgb(0x132e3d),Teal=Rgb(0x62e0cc),
            White=Rgb(0xedf5f7),Muted=Rgb(0x9cb9c7),Gold=Rgb(0xf2ce87);
        public static Color Rgb(int v) {return Color.FromArgb((v>>16)&255,(v>>8)&255,v&255);}
        int S(float n) {return (int)Math.Round(n*k);}
        Rectangle R(float x,float y,float w,float h) {return new Rectangle(S(x),S(y),S(x+w)-S(x),S(y+h)-S(y));}
        Font F(float size,bool bold) {return new Font("Microsoft YaHei UI",size*k,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);}
        ActionButton ButtonAt(string label,int x,int y,int w,int h,int size,bool primary,bool link,int order,EventHandler cb) {
            var b=new ActionButton(primary,link);
            b.Text=label;b.AccessibleName=label;b.TabIndex=order;b.Font=F(size,primary);
            b.Bounds=R(x,y,w,h);
            b.Click+=cb;Controls.Add(b);
            return b;
        }
        Label LabelAt(string value,int x,int y,int w,int h,int size,Color ink,bool bold,bool right) {
            var l=new Label{AutoSize=false,Text=value,UseMnemonic=false,BackColor=Notice,ForeColor=ink,Font=F(size,bold),
                TextAlign=right?ContentAlignment.MiddleRight:ContentAlignment.MiddleLeft,Bounds=R(x,y,w,h),Padding=Padding.Empty,Margin=Padding.Empty};
            Controls.Add(l);
            return l;
        }
        public InstallerForm(int forcedScale) {
            preview=forcedScale>0;
            AutoScaleMode=AutoScaleMode.None;
            SetStyle(ControlStyles.OptimizedDoubleBuffer|ControlStyles.AllPaintingInWmPaint|ControlStyles.UserPaint,true);
            StartPosition=FormStartPosition.CenterScreen;
            FormBorderStyle=FormBorderStyle.FixedSingle;
            MaximizeBox=false;
            BackColor=Fill;
            ForeColor=White;
            Text="战舰世界 0.7.12 离线端  ·  安装与更新  ·  2026.12.16";
            Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            AccessibleName=Text+"　离线端作者 蟑螂锅锅";
            using(Graphics g=CreateGraphics()) {
                Rectangle screen=Screen.FromPoint(Cursor.Position).WorkingArea;
                float max=Math.Min((screen.Width-24f)/W,(screen.Height-66f)/H);
                k=preview ? forcedScale/100f : Math.Max(.75f,Math.Min(max,g.DpiX/96f));
            }
            ClientSize=new Size(S(W),S(H));
            using(Stream stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("Banner.png"))
                using(Image b=Image.FromStream(stream))banner=new Bitmap(b);
            LabelAt("免费声明",81,177,140,30,18,Gold,true,false);
            byline=LabelAt("离线端作者　蟑螂锅锅",373,177,335,30,16,White,true,true);
            fee=LabelAt("本离线端完全免费，禁止收费。",81,209,621,25,15,White,true,false);
            LabelAt("如被收费，请保留付款记录、聊天截图等证据，向 B 站用户「蟑螂锅锅」提交。",81,234,638,26,15,Rgb(0xd2e5ed),false,false);
            source=new TextBox{BorderStyle=BorderStyle.None,TabIndex=0,BackColor=Input,ForeColor=White,Font=F(16,false),
                 AccessibleName="原版客户端或离线端目录",MaxLength=244,AutoSize=true,ReadOnly=false,ShortcutsEnabled=true};
            var inputRect=R(47,323,545,44);
            source.Bounds=new Rectangle(inputRect.X,inputRect.Y+(inputRect.Height-source.PreferredHeight)/2,inputRect.Width,source.PreferredHeight);
            source.TextChanged+=delegate{RefreshPath();};
            source.GotFocus+=delegate{Invalidate();};source.LostFocus+=delegate{Invalidate();};
            Controls.Add(source);
            browse=ButtonAt("浏览…",620,323,106,44,16,false,false,1,Browse);
            location=ButtonAt("更改位置",642,376,87,34,14,false,true,2,ChangeLocation);
            go=ButtonAt("一键安装",523,445,203,55,20,true,false,3,Start);
            switchDir=ButtonAt("切换目录 ▾",612,282,118,34,14,false,true,4,delegate{choices.Show(switchDir,0,switchDir.Height);});
            switchDir.Visible=false;
            choices.ShowImageMargin=false;
            choices.Font=F(15,false);
            go.Enabled=preview;
            tips.InitialDelay=450;
            tips.SetToolTip(source,"可选择原版游戏根目录，或包含 Start-0712.cmd 的离线端目录。");
            tips.SetToolTip(location,"在同一磁盘另选父目录，不会覆盖现有的安装或存档。");
            AcceptButton=go;
            FormClosing+=ClosingWindow;
            Shown+=delegate {
                if(preview)return;
                Search();
            };
        }
        protected override void Dispose(bool disposing) {
            if(disposing){if(banner!=null)banner.Dispose();tips.Dispose();choices.Dispose();}
            base.Dispose(disposing);
        }
        void Choose(string path) {
            source.Text=path;
            source.SelectionStart=0;source.SelectionLength=0;
            RefreshPath();
            if(go.Enabled)go.Focus();else source.Focus();
        }
        void Search() {
            searching=true;
            RefreshPath();
            string home=AppDomain.CurrentDomain.BaseDirectory;
            var scan=new Thread(delegate() {
                Choice[] list;
                try {list=Install.Detect(home).ToArray();}
                catch(Exception) {list=new Choice[0];}
                try {
                    BeginInvoke((Action)delegate{
                        searching=false;
                        if(IsDisposed||Disposing)return;
                        foreach(var item in list) {
                            string path=item.Root;
                            choices.Items.Add(item.Heading+"    "+path.Replace("&","&&"),null,delegate{
                                if(!busy&&!done)Choose(path);
                            });
                        }
                        if(busy||done)return;
                        if(list.Length>0 && source.Text.Length==0)Choose(list[0].Root);
                        else RefreshPath();
                    });
                } catch(InvalidOperationException) {}
            });
            scan.IsBackground=true;
            scan.SetApartmentState(ApartmentState.STA);
            scan.Start();
        }
        void ReflectMode() {
            location.Text=Current?"打开目录":"更改位置";
            location.AccessibleName=location.Text;
            location.Visible=Current || mode==SourceKind.Stock;
            location.Enabled=location.Visible;
            switchDir.Visible=choices.Items.Count>1;
            go.Text=Current?"完成":Upgrading?"一键更新":mode==SourceKind.Stock?"一键安装":"选择目录";
            go.AccessibleName=go.Text;
            go.Enabled=Current || (target.Length>0 && note.Length==0) || mode==SourceKind.None;
            tips.SetToolTip(location,target.Length>0?target:"请先选择游戏本体。");
            if(source.Text.Length>0)tips.SetToolTip(source,source.Text);
        }
        void RefreshPath() {
            if(busy||done||preview)return;
            note="";extra="";
            string old=stock;stock="";target="";mode=SourceKind.None;
            if(!String.IsNullOrWhiteSpace(source.Text)) {
                try {
                    Choice choice=Install.Identify(source.Text);
                    mode=choice.Kind;
                    if(mode==SourceKind.Stock) {
                        stock=choice.Root;
                        if(old!=stock || String.IsNullOrEmpty(parent)) parent=Install.DefaultParent(stock);
                        target=Install.Target(parent);
                        Install.ValidateTarget(stock,parent);
                    } else if(Upgrading||Current)target=choice.Root;
                    else note=choice.Problem;
                } catch(Exception e) {if(mode==SourceKind.None)mode=SourceKind.Blocked;note=e.Message;}
            }
            ReflectMode();
            Invalidate();
        }
        string Pick(string title,string current) {
            using(var picker=new FolderBrowserDialog()) {
                picker.Description=title;
                picker.SelectedPath=Directory.Exists(current)?current:"";
                picker.ShowNewFolderButton=true;
                if(picker.ShowDialog(this)==DialogResult.OK)return picker.SelectedPath;
            }
            return "";
        }
        void Browse(object sender,EventArgs e) {
            if(busy||done)return;
            string s=Pick("选择含 bin 的原版游戏目录，或含 Start-0712.cmd 的离线端目录。",source.Text);
            if(s.Length==0)return;
            try {
                var found=Install.Identify(s);
                Choose(found.Kind==SourceKind.Blocked?s:found.Root);
            } catch(Exception){Choose(s);}
        }
        void ChangeLocation(object sender,EventArgs e) {
            if(done||Current) {
                try{Process.Start(new ProcessStartInfo("explorer.exe","\""+target+"\""){UseShellExecute=true});}
                catch(Exception ex){MessageBox.Show(this,ex.Message,Text,MessageBoxButtons.OK,MessageBoxIcon.Information);}
                return;
            }
            if(busy||stock.Length==0)return;
            string s=Pick("选择游戏所在磁盘的父目录，程序会在其中创建 WWS-Offline-0712 文件夹。",parent);
            if(s.Length==0)return;
            parent=s;RefreshPath();
        }
        void BusyControls() {
            source.Visible=browse.Visible=!busy&&!done;
            switchDir.Visible=!busy&&!done&&choices.Items.Count>1;
            location.Visible=!busy;
            if(done){location.Text="打开目录";location.AccessibleName=location.Text;location.Enabled=true;}
            go.Text=busy?(Upgrading?"取消更新":"取消安装"):done?"完成":"一键安装";
            go.AccessibleName=go.Text;
            go.Enabled=true;
            AcceptButton=busy?null:go;
            if(busy)ActiveControl=null;
            Invalidate();
        }
        void ClosingWindow(object sender,FormClosingEventArgs e) {
            if(!busy)return;
            e.Cancel=true;
            if(!cancelling)CancelInstall();
        }
        void CancelInstall() {
            if(job==null || job.Committing || cancelling)return;
            string task=Upgrading?"更新":"安装";
            if(MessageBox.Show(this,"确认取消本次"+task+"？已生成的临时文件将被清理。","取消"+task,MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
            if(job==null||job.Committing||!busy)return;
            job.Cancel=cancelling=true;
            go.Enabled=false;phase="正在清理临时文件";Invalidate();
        }
        void Start(object sender,EventArgs e) {
            if(done){Close();return;}
            if(busy){CancelInstall();return;}
            if(Current){Close();return;}
            if(mode==SourceKind.None){Browse(sender,e);return;}
            var requested=mode;
            string requestedTarget=target;
            RefreshPath();
            if(mode!=requested || target!=requestedTarget || target.Length==0 || note.Length>0 || preview)return;
            bool update=Upgrading;
            busy=true;
            percent=0;
            phase=update?"正在准备更新":"正在准备安装";
            note=""; extra="";
            BusyControls();
            string file=Application.ExecutablePath,input=update?target:stock,where=parent;
            string desktop=Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            job=new Install();
            job.Report=delegate(int p,string label) {
                BeginInvoke((Action)delegate {
                    if(!busy||cancelling)return;
                    percent=p;phase=label;
                    if(p>=(update?77:98))go.Enabled=false;
                    Invalidate();
                });
            };
            Thread run=new Thread(delegate() {
                try {
                    var installed=update ? new InstallResult{Target=input,Backup=job.Update(file,input)}
                                         : job.Run(file,input,where,desktop);
                    BeginInvoke((Action)delegate{Finish(installed,null);});
                } catch(Exception ex) {
                    BeginInvoke((Action)delegate{Finish(null,ex);});
                }
            });
            run.SetApartmentState(ApartmentState.STA);
            run.Start();
        }
        void Finish(InstallResult installed,Exception problem) {
            busy=cancelling=false; job=null;result=installed;
            done=installed!=null;
            if(done)target=result.Target;
            BusyControls();
            if(done) {
                if(result.Warning!=null) MessageBox.Show(this,result.Warning,"离线端已安装",MessageBoxButtons.OK,MessageBoxIcon.Information);
            } else {
                string task=Upgrading?"更新":"安装";
                RefreshPath();
                if(problem is OperationCanceledException)extra="已取消"+task+"，临时文件已清理。";
                else {
                    string text=problem==null?"请核对游戏目录。":problem.Message;
                    if(problem is UnauthorizedAccessException)text="当前目录不可写。请检查目录权限。\n"+text;
                    MessageBox.Show(this,text,"未完成"+task,MessageBoxButtons.OK,MessageBoxIcon.Warning);
                    extra="请根据提示检查后重试。";
                }
            }
            Invalidate();
        }


        void TextAt(Graphics g,string text,int x,int y,int w,int h,float size,Color ink,bool bold=false,bool right=false,bool path=false) {
            using(Font font=F(size,bold)) {
                var flags=TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding|TextFormatFlags.SingleLine|
                    (right?TextFormatFlags.Right:TextFormatFlags.Left)|(path?TextFormatFlags.PathEllipsis:TextFormatFlags.EndEllipsis);
                TextRenderer.DrawText(g,text,font,R(x,y,w,h),ink,flags);
            }
        }
        void Box(Graphics g,int x,int y,int w,int h,Color color) {
            using(var b=new SolidBrush(color))g.FillRectangle(b,R(x,y,w,h));
        }
        void Line(Graphics g,int x,int y,int x2,int y2,Color c,float line=1) {
            using(var p=new Pen(c,Math.Max(1,k*line))) g.DrawLine(p,S(x),S(y),S(x2),S(y2));
        }
        void Seal(Graphics g) {
            g.SmoothingMode=SmoothingMode.AntiAlias;
            using(var p=new Pen(Gold,Math.Max(1.4f,1.6f*k))) {
                g.DrawPolygon(p,new[]{new Point(S(57),S(186)),new Point(S(68),S(190)),new Point(S(68),S(198)),
                    new Point(S(65),S(204)),new Point(S(57),S(210)),new Point(S(49),S(204)),new Point(S(46),S(198)),new Point(S(46),S(190))});
                g.DrawLines(p,new[]{new Point(S(52),S(197)),new Point(S(56),S(201)),new Point(S(63),S(194))});
            }
            g.SmoothingMode=SmoothingMode.None;
        }
        protected override void OnPaint(PaintEventArgs e) {
            if(banner==null || k<=0)return;
            Graphics g=e.Graphics;
            g.Clear(Fill);
            g.InterpolationMode=InterpolationMode.HighQualityBicubic;
            g.PixelOffsetMode=PixelOffsetMode.HighQuality;
            g.DrawImage(banner,R(0,0,W,154));
            g.PixelOffsetMode=PixelOffsetMode.Default;
            Box(g,35,30,23,3,Teal);
            TextAt(g,"0.7.12    /    离线端安装与更新",69,18,360,26,14,Teal,true);
            TextAt(g,"战舰世界",32,45,408,57,40,White,true);
            TextAt(g,"2026.12.16      自动识别版本  ·  不含游戏本体",35,105,410,27,16,Rgb(0xc8e0e7));
            Line(g,0,153,W,153,Rgb(0x355663));
            Box(g,33,169,694,103,Notice);
            Box(g,33,169,3,103,Gold);
            Seal(g);
            if(!busy&&!done) {
                string title=Upgrading?"已识别旧版离线端":Current?"已是最新版":mode==SourceKind.Stock?"已识别原版客户端":"游戏或离线端目录";
                TextAt(g,title,34,284,224,30,17,White,true);
                string hint=Upgrading?"2026.12.14   →   2026.12.16":Current?"2026.12.16    无需重复更新":mode==SourceKind.Stock?"Steam    0.7.12.1219756":searching?"正在查找本机安装位置…":"可浏览或粘贴目录";
                TextAt(g,hint,260,285,choices.Items.Count>1?336:466,30,15,Upgrading||Current?Teal:Muted,false,true);
                Box(g,34,323,575,44,Input);
                using(var pen=new Pen(source.Focused && !preview ? Teal : Rgb(0x355565),Math.Max(1f,k)))
                    g.DrawRectangle(pen,S(34),S(323),S(575)-1,S(44)-1);
                string detail=Upgrading?"原地更新    "+target:Current?"可继续使用原快捷方式或 Start-0712.cmd。":
                    target.Length>0?"安装位置    "+target:"新装选原版客户端，更新选含 Start-0712.cmd 的目录。";
                TextAt(g,detail,35,377,Upgrading?690:595,31,14,Muted,false,false,true);
            } else if(busy) {
                TextAt(g,phase,34,288,560,35,19,White,true);
                TextAt(g,percent+"%",560,288,164,35,20,Teal,true,true);
                Box(g,35,339,690,9,Rgb(0x253f50));
                if(percent>0)Box(g,35,339,Math.Max(1,(int)(690*percent/100f)),9,Teal);
                TextAt(g,(Upgrading?"更新位置    ":"安装位置    ")+target,35,370,689,35,14,Muted,false,false,true);
            } else {
                TextAt(g,Upgrading?"更新完成    2026.12.16":"安装完成",34,285,600,38,22,Teal,true);
                string msg=Upgrading?"可从原快捷方式或安装目录里的 Start-0712.cmd 启动。":
                  (result!=null&&result.Link!=null)?"双击桌面的「"+Path.GetFileNameWithoutExtension(result.Link)+"」即可启动。":"请打开下方安装目录启动游戏。";
                TextAt(g,msg,35,326,688,34,16,White);
                if(Upgrading)TextAt(g,"旧文件备份    "+result.Backup,35,354,688,22,14,Muted,false,false,true);
                else TextAt(g,"也可在 WWS-Offline-0712 文件夹内双击 Start-0712.cmd。",35,354,688,22,14,Muted,false,true);
                TextAt(g,"安装位置    "+target,35,377,595,31,14,Muted,false,false,true);
            }
            Line(g,34,421,726,421,Rgb(0x294251));
            if(!done&&!busy&&note.Length>0) {
                using(var f=F(14,false))TextRenderer.DrawText(g,note,f,R(35,439,469,63),Gold,TextFormatFlags.WordBreak|TextFormatFlags.NoPrefix|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPadding);
            } else {
                string first=done?"首次启动请在游戏内注册本地账号":busy?"请保持原版游戏目录不变":"同盘独立安装，保留原版游戏文件";
                string second=done?"进入港口后按 F9，可在「玩家资料」修改名字。":busy?"安装完成后将创建桌面快捷方式。":"需要 NTFS 磁盘和至少 3 GB 可用空间。";
                if(Upgrading) {
                    first=done?"原有账号、存档和设置已保留":busy?"正在更新此离线端，请勿启动游戏":"原地更新，保留账号、存档和设置";
                    second=done?"备份只包含被替换的旧文件。":busy?"更新完成后可继续使用原快捷方式。":"请先退出游戏和本地服务，预留 350 MB 空间。";
                } else if(Current) {
                    first="这个离线端已是 12 月 16 日版";
                    second="保留现有安装和存档，无需再次操作。";
                } else if(mode==SourceKind.None) {
                    first=searching?"正在识别原版客户端和离线端":"请选择原版客户端或已有离线端";
                    second="首次安装需要 Steam 原版 0.7.12.1219756。";
                }
                if(extra.Length>0)first=extra;
                TextAt(g,first,35,442,473,30,16,White,true);
                TextAt(g,second,35,474,473,26,14,Muted);
            }
            base.OnPaint(e);
        }

#if GRAPHICS
        public void Render(string dir,int scale) {
            if(!preview)throw new InvalidOperationException();
            stock=@"D:\Games\WWS0.7.12";
            mode=SourceKind.Stock;
            parent=@"D:\Games";
            target=Install.Target(parent);
            source.Text=stock;
            source.SelectionStart=0;source.SelectionLength=0;
            source.Enabled=true;
            location.Enabled=go.Enabled=true;
            CreateControl();
            foreach(Control c in Controls)c.CreateControl();
            if(fee.Text.IndexOf("完全免费")<0 || byline.Text.IndexOf("蟑螂锅锅")<0) throw new Exception("Installer notice missing");
            foreach(var l in Controls.OfType<Label>()) {
                Size req=TextRenderer.MeasureText(l.Text,l.Font,new Size(3000,3000),TextFormatFlags.SingleLine|TextFormatFlags.NoPrefix);
                if(req.Width>l.Width || req.Height>l.Height)throw new Exception("Clipped label: "+l.Text+" "+req+" -> "+l.Size);
            }
            SaveForm(dir,"preview-"+scale+".png");
            if(scale==100) {
                busy=true;percent=63;phase="正在安装离线服务与舰船资源";BusyControls();
                SaveForm(dir,"progress.png");
                done=true;busy=false;
                result=new InstallResult{Target=target,Link=Install.Shortcut+".lnk"};
                BusyControls();
                SaveForm(dir,"complete.png");
                busy=done=false;BusyControls();
            }
            choices.Items.Add("原版客户端");choices.Items.Add("旧版离线端");
            mode=SourceKind.Upgrade;
            source.Text=target;source.SelectionStart=0;
            ReflectMode();go.Enabled=true;
            SaveForm(dir,"upgrade-"+scale+".png");
            if(scale==100) {
                mode=SourceKind.Current;ReflectMode();location.Enabled=go.Enabled=true;
                SaveForm(dir,"current.png");
                mode=SourceKind.Upgrade;done=true;
                result=new InstallResult{Target=target,Backup=@"D:\Games\W71-14-219cade2"};
                BusyControls();
                SaveForm(dir,"upgraded.png");
            }
        }
        void SaveForm(string dir,string name) {
            using(var output=new Bitmap(ClientSize.Width,ClientSize.Height,PixelFormat.Format32bppArgb)) {
                // Draw at actual client scale, including the native text box and all static labels.
                using(var canvas=Graphics.FromImage(output))OnPaint(new PaintEventArgs(canvas,ClientRectangle));
                foreach(Control c in Controls.Cast<Control>().Reverse()){
                    if((c==source||c==browse)&&(busy||done) || c==location&&(busy||Upgrading&&!done) ||
                       c==switchDir&&(busy||done||choices.Items.Count<2))continue;
                    using(var layer=new Bitmap(c.Width,c.Height)) {
                        c.DrawToBitmap(layer,c.ClientRectangle);
                        using(var g=Graphics.FromImage(output))g.DrawImageUnscaled(layer,c.Location);
                    }
                }
                output.Save(Path.Combine(dir,name),ImageFormat.Png);
            }
        }
#endif
    }
}
