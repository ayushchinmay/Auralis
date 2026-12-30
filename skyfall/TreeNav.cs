// One picked desktop tree. Reviewed menu changes require a separate
// one-shot mode with an exact path, state and prior identity.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

static partial class TreeNav
{
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, int which);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h, uint flags);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point point);

    static IntPtr window, owner;
    static Process app;
    static uint thread;
    static long started;
    static EventWaitHandle stop;
    static readonly Stopwatch age = Stopwatch.StartNew();
    static string[] labels, ids;
    static string anchor, selected;
    static int remaining, menuMoves;
    static bool combined;
    static bool pending, kicad, audacity;
    static InkLayer pointer;
    static NavigationPointer travel;
    static string failure = "unavailable";

    static void Require(bool ok, string reason = null)
    {
        if (ok) return;
        if (reason != null) failure = reason;
        throw new InvalidOperationException();
    }

    static void Check()
    {
        Require(!stop.WaitOne(0), "interrupted");
        int pid;
        Require(age.ElapsedMilliseconds < 25000 && !app.HasExited &&
                GetWindowThreadProcessId(window,out pid) == thread && pid == app.Id &&
                GetAncestor(window,2) == window && GetWindow(window,4) == owner &&
                (owner == IntPtr.Zero || (GetWindowThreadProcessId(owner,out pid) != 0 && pid == app.Id)) &&
                IsWindowVisible(window) && IsWindowEnabled(window) && !IsIconic(window));
    }

    static string Label(string token)
    {
        Require(Regex.IsMatch(token,@"\A[A-Za-z0-9+/=]{4,64}\z"));
        byte[] bytes = Convert.FromBase64String(token);
        string label = Encoding.ASCII.GetString(bytes);
        Require(Convert.ToBase64String(bytes) == token && label.Length >= 2 && label.Length <= 48 &&
                Regex.IsMatch(label,@"\A[a-z][a-z0-9]*(?:[ -][a-z0-9]+){0,5}\z"));
        return label;
    }

    static string Id(AutomationElement node)
    {
        int[] id = node.GetRuntimeId();
        Require(id != null && id.Length > 0);
        return String.Join(",",id);
    }

    static bool Plain(AutomationElement node)
    {
        var c = node.Current;
        if (c.ProcessId != app.Id || c.IsPassword) return false;
        object pattern;
        if (node.TryGetCurrentPattern(TextPattern.Pattern,out pattern)) return false;
        return !node.TryGetCurrentPattern(ValuePattern.Pattern,out pattern) ||
               ((ValuePattern)pattern).Current.IsReadOnly;
    }

    static bool Safe(AutomationElement node)
    {
        return Plain(node) && node.Current.IsEnabled && !node.Current.IsOffscreen;
    }

    static bool Container(ControlType type)
    {
        return type == ControlType.Pane || type == ControlType.Group || type == ControlType.Custom ||
               type == ControlType.Tab || type == ControlType.TabItem;
    }

    static AutomationElement Tree(bool allowAbsent = false)
    {
        Check();
        app.Refresh();
        Require(app.StartTime.Ticks == started);
        var root = AutomationElement.FromHandle(window);
        Require((root.Current.ControlType == ControlType.Window || Container(root.Current.ControlType)) && Safe(root));
        // Do not descend into documents, edits, menus, owned windows or the
        // tree itself. Tree items are examined only at the requested depth.
        AutomationElement tree = null;
        var queue = new Queue<AutomationElement>();
        if (kicad || audacity) tree = PreferencesTree(root);
        else queue.Enqueue(root);
        int budget = 320;
        while (queue.Count > 0) {
            Check();
            var children = queue.Dequeue().FindAll(TreeScope.Children,Automation.ControlViewCondition);
            budget -= children.Count;
            Require(budget >= 0);
            foreach (AutomationElement child in children) {
                var type = child.Current.ControlType;
                if (type == ControlType.Tree) {
                    Require(tree == null,anchor == null ? "ambiguous" : "changed");
                    tree = child;
                } else if (Container(type) && Safe(child)) queue.Enqueue(child);
            }
        }
        if (allowAbsent && tree == null && anchor == null && !kicad) return null;
        Require(tree != null && Safe(tree));
        // A provider can hide intermediate nodes from the control view.
        var chain = new List<string> { Id(tree) };
        var node = tree;
        while (!Automation.Compare(node,root)) {
            node = TreeWalker.RawViewWalker.GetParent(node);
            Require(node != null && chain.Count < 24 && Safe(node) &&
                    (Automation.Compare(node,root) || Container(node.Current.ControlType)));
            chain.Add(Id(node));
        }
        string key = String.Join("|",chain);
        if (anchor == null) anchor = key;
        Require(anchor == key,"changed");
        return tree;
    }

    // Initialize UIA only after selecting the process DPI context.
    static class Filters
    {
        public static readonly Condition Items = new AndCondition(Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.TreeItem));
        public static readonly Condition UnsafeHeader = new OrCondition(
            new PropertyCondition(AutomationElement.IsPasswordProperty,true),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Edit),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.ComboBox),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Document),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Window));
    }

    static bool DirectChild(AutomationElement parent, AutomationElement item)
    {
        // Reject a skipped control, input, embedded document or nested
        // window even if the control-view provider flattened its subtree.
        var node = item;
        for (int depth = 0; depth < 12; ++depth) {
            node = TreeWalker.RawViewWalker.GetParent(node);
            if (node == null) return false;
            if (Automation.Compare(node,parent))
                return Automation.Compare(parent,TreeWalker.ControlViewWalker.GetParent(item));
            if (node.Current.IsControlElement || !Container(node.Current.ControlType) || !Safe(node)) return false;
        }
        return false;
    }

    static AutomationElement Child(AutomationElement parent, int level)
    {
        // Filter within UIA. Only inspect the exact candidate's patterns
        // and ancestors, even in a tree with hundreds of other labels.
        var items = parent.FindAll(TreeScope.Children,new AndCondition(Filters.Items,
            new PropertyCondition(AutomationElement.IsPasswordProperty,false),
            new PropertyCondition(AutomationElement.NameProperty,labels[level],PropertyConditionFlags.IgnoreCase)));
        Check();
        if (items.Count == 0) {
            Require(ids[level] == null,"changed");
            return null;
        }
        // A disabled or clipped sibling with the same label is ambiguous.
        Require(items.Count == 1,ids[level] == null ? "ambiguous" : "changed");
        var hit = items[0];
        var rect = hit.Current.BoundingRectangle;
        Require(Safe(hit) && DirectChild(parent,hit) && !rect.IsEmpty && rect.Width > 0 && rect.Height > 0 &&
                hit.FindFirst(TreeScope.Children,Filters.UnsafeHeader) == null &&
                String.Equals(hit.Current.Name,labels[level],StringComparison.OrdinalIgnoreCase));
        string id = Id(hit);
        if (ids[level] == null) {
            Require(!ids.Contains(id));
            ids[level] = id;
        }
        Require(ids[level] == id,"changed");
        return hit;
    }

    sealed class Target
    {
        public Rectangle box;
        public Action perform;
        public bool done, selecting;
        public AutomationElement branch, selectionItem;

        public Target(Rectangle box, Action perform, bool done, bool selecting)
        {
            this.box = box;
            this.perform = perform;
            this.done = done;
            this.selecting = selecting;
        }
    }

    static Target Read(int level)
    {
        var tree = Tree();
        if (audacity || (kicad && (wanted != null || tree.Current.ControlType == ControlType.Pane)))
            return ClassicPage(tree,level);
        var parent = tree;
        for (int i = 0; i <= level; ++i) {
            Check();
            var item = Child(parent,i);
            if (item == null) return null;
            var r = item.Current.BoundingRectangle;
            var box = new Rectangle((int)r.X,(int)r.Y,(int)r.Width,(int)r.Height);
            if (i == labels.Length - 1) {
                var selector = (SelectionItemPattern)item.GetCurrentPattern(SelectionItemPattern.Pattern);
                var container = selector.Current.SelectionContainer;
                // Some WPF peers omit the container. Require the complete
                // raw and control-view hierarchy on every read regardless.
                Require(container == null || Automation.Compare(container,tree));
                bool chosen = selector.Current.IsSelected;
                object pattern;
                if (tree.TryGetCurrentPattern(SelectionPattern.Pattern,out pattern)) {
                    var state = ((SelectionPattern)pattern).Current;
                    Require(!state.CanSelectMultiple);
                    var entries = state.GetSelection();
                    Require(entries.Length <= 1);
                    string active = entries.Length == 0 ? "" : Id(entries[0]);
                    if (selected == null) selected = active;
                    Require(active == selected || (pending && active == ids[level]),"changed");
                    Require(entries.Length == 0 || chosen == (active == ids[level]));
                }
                Check();
                return new Target(box,selector.Select,chosen,true) { selectionItem = item };
            }
            var expand = (ExpandCollapsePattern)item.GetCurrentPattern(ExpandCollapsePattern.Pattern);
            var current = expand.Current.ExpandCollapseState;
            if (i == level) {
                Require(current != ExpandCollapseState.LeafNode,"missing");
                Require(current == ExpandCollapseState.Expanded || current == ExpandCollapseState.Collapsed);
                Check();
                return new Target(box,expand.Expand,current == ExpandCollapseState.Expanded,false) { branch = item };
            }
            Require(current == ExpandCollapseState.Expanded,"changed");
            parent = item;
        }
        throw new InvalidOperationException();
    }

    static bool PointAt(Target target, string caption = null, string tool = "point")
    {
        caption = caption ?? (target.selecting ? "Selecting page" : "Expanding category");
        if (tool == "point") {
            Rectangle screen;
            if (!VisibleTarget(target.box,out screen)) return false;
            if (travel == null) travel = new NavigationPointer(stop);
            travel.Post(Ink.ForControl(tool,target.box,screen,caption),screen,1f);
            return true;
        }
        var layer = DrawTarget(target.box,caption,tool,true,Rectangle.Empty);
        if (layer == null) return false;
        ClearPointer();
        pointer = layer;
        pointer.ShowPassive();
        return true;
    }

    static void ClearPointer()
    {
        if (travel != null) { travel.Dispose(); travel = null; }
        if (pointer != null) { pointer.Dispose(); pointer = null; }
    }

    static bool VisibleTarget(Rectangle box, out Rectangle screen)
    {
        screen = Rectangle.Empty;
        if (box.Width <= 0 || box.Height <= 0 || box.Width > 4000 || box.Height > 300) return false;
        screen = System.Windows.Forms.Screen.FromRectangle(box).Bounds;
        int pid;
        return screen.Contains(box) && GetWindowThreadProcessId(WindowFromPoint(
            new Point(box.Left + box.Width/2,box.Top + box.Height/2)),out pid) != 0 && pid == app.Id;
    }

    static InkLayer DrawTarget(Rectangle box, string caption, string tool, bool cursor, Rectangle avoid)
    {
        Rectangle screen;
        if (!VisibleTarget(box,out screen)) return null;
        var ink = Ink.ForControl(tool,box,screen,caption);
        var bounds = InkLayer.DrawingBounds(ink,screen,1f);
        if (!avoid.IsEmpty && bounds.IntersectsWith(avoid)) ink.Target = Rectangle.Union(box,avoid);
        var layer = new InkLayer(bounds);
        try {
            layer.Render(g => ink.Paint(g,bounds,1f,1,cursor));
            return layer;
        } catch {
            layer.Dispose();
            throw;
        }
    }

    // A lazy tree can report Expanded long before its children are ready.
    // Observe only a non-password placeholder directly under the bound item.
    // Re-read every ancestor and runtime ID without repeating the expansion.
    static void AwaitBranch(Target target, int level)
    {
        if (target.branch == null) return;
        var names = new[] { "Loading", "Loading...", "Loading\u2026", "Please wait", "Please wait...", "Please wait\u2026" };
        var loading = new AndCondition(Filters.Items,
            new PropertyCondition(AutomationElement.IsPasswordProperty,false),
            new OrCondition(names.Select(name => (Condition)new PropertyCondition(
                AutomationElement.NameProperty,name,PropertyConditionFlags.IgnoreCase)).ToArray()));
        long deadline = age.ElapsedMilliseconds + 2200;
        while (target.branch.FindFirst(TreeScope.Children,loading) != null) {
            Require(age.ElapsedMilliseconds < deadline,"uncertain");
            Require(!stop.WaitOne(65),"interrupted");
            target = Read(level);
            Require(target != null && target.done && target.branch != null,"changed");
        }
        Check();
    }

    static void Move(Target target, int level)
    {
        Require(remaining > (wanted != null && !target.selecting ? 1 : 0),"limit");
        Check();
        PointAt(target);
        int index = wanted == null ? level+1 : budget-remaining+1;
        Console.WriteLine((target.selecting ? "select " : "expand ") + index);
        Console.Out.Flush();
        Require(Console.ReadLine() == "go","interrupted");
        failure = "changed";
        Check();
        var selection = PassiveSelection(target.selectionItem);
        if (wanted != null) ConfirmSearch(target.selecting);
        var fresh = Read(level);
        Require(fresh != null && !fresh.done && fresh.selecting == target.selecting);
        Check();
        pending = true;
        if (selection != null) selection.Select(TakeSelection); else fresh.perform();
        --remaining;
        long deadline = age.ElapsedMilliseconds + 1050;
        bool seen = false;
        do {
            var after = Read(level);
            Require(after != null);
            if (seen) {
                Require(after.done);
                if (wanted != null && target.selecting) ConfirmSearch(true);
                pending = false;
                AwaitBranch(after,level);
                return;
            }
            seen = after.done;
            Require(!stop.WaitOne(seen ? 45 : 25),"interrupted");
        } while (age.ElapsedMilliseconds < deadline);
        throw new TimeoutException();
    }

    // Continue in this process for exactly one page search. The controller
    // independently verifies the dialog caption and foreground transition.
    static string Handoff(string status, int limit, bool locate)
    {
        bool same = locate && status == "missing" && menuMoves == 0;
        if (!same && status != "dispatched") return status;
        ClearPointer();
        Console.WriteLine(status);
        Console.Out.Flush();
        var line = Console.ReadLine();
        Require(line != null && Regex.IsMatch(line,@"\Abind [1-9][0-9]{0,18}\z"),"interrupted");
        var target = new IntPtr(long.Parse(line.Substring(5)));
        failure = "changed";
        if (same) Require(target == window);
        else {
            Require(menuMoves >= 2 && target != window && !IsWindowEnabled(window) &&
                    GetWindow(window,6) == target && GetWindow(target,4) == window);
            owner = window;
            window = target;
        }
        // Keep the original thread, process, start time and stop event.
        app.Refresh();
        Require(app.StartTime.Ticks == started && !pending && menuMoves < limit);
        Check();
        return Navigate(limit - menuMoves, same);
    }

    static string Navigate(int pageBudget = 0, bool existingSurface = false, string firstMode = null)
    {
        Check();
        string line = Console.ReadLine();
        if (firstMode == "setmark") return SetMark(line);
        bool containing = firstMode == "containing" || firstMode == "checkmenu" || firstMode == "inspectmark";
        bool searchMenu = firstMode == "seek" || containing;
        // Up to five base64 aliases for explicitly requested display rows.
        // Keep the original budget for the search path and its opaque tags.
        int extras = firstMode == "inspectmark" ? 326 : containing ? 196 : 0;
        Require(line != null && line.Length <= (searchMenu ? 1024 + extras : 340));
        if (searchMenu) {
            var tokens = line.Split(' ');
            Require(owner == IntPtr.Zero && tokens.Length >= 6 && tokens.Length <= 69 && tokens[0] == firstMode &&
                    Regex.IsMatch(tokens[1], @"\A(?:[1-9]|1[0-6])\z"));
            int extra = containing && tokens[3].StartsWith("+", StringComparison.Ordinal) ? tokens[3].Length + 1 : 0;
            Require(line.Length - extra <= 1024);
            var choices = MenuLabels(tokens, 2, true, containing);
            inspectMark = firstMode == "inspectmark";
            if (inspectMark) Require(DisplaySearch(choices[0]));
            readCheckmark = firstMode == "checkmenu" || inspectMark;
            return SeekMenu(choices, int.Parse(tokens[1]), containing);
        }
        if (firstMode == "branches") {
            var tokens = line.Split(' ');
            Require(owner == IntPtr.Zero && tokens.Length >= 2 && tokens.Length <= 6 && tokens[0] == "branches");
            var path = MenuLabels(tokens, 1, false);
            return OpenBranches(path);
        }
        // A prepared top-level helper must start in the granted mode.
        // Handoff still requires the ordinary checked menu response and bind.
        if (firstMode == "control" || firstMode == "pair")
            Require(line.StartsWith(firstMode + "-",StringComparison.Ordinal));
        else if (firstMode != null) Require(line.StartsWith(firstMode + " ",StringComparison.Ordinal));
        if (!kicad && !audacity && line == "dialog") {
            var before = DialogSheet();
            Pause(65);
            Require(before.Same(DialogSheet()),"changed");
            Check();
            return "verified";
        }
        if (audacity && line == "dialog") {
            Tree();
            Check();
            return "verified";
        }
        var fields = line.Split(' ');
        if (!kicad && !audacity &&
            ((fields.Length >= 4 && Regex.IsMatch(fields[0],@"\Adiscover-(?:0|(?:[1-9]|1[0-5])(?:-[1-5])?)\z")) ||
             (fields.Length == 3 && Regex.IsMatch(fields[0],@"\Acontrol-(?:0|(?:[1-9]|1[0-5])(?:-[1-5])?)\z")) ||
             (fields.Length == 4 && Regex.IsMatch(fields[0],@"\Apair-(?:0|(?:[1-9]|1[0-5])(?:-[1-5])?)\z")) ||
             (fields.Length == 4 && Regex.IsMatch(fields[0],@"\Aaudio-(?:0|[1-6](?:-[1-5])?)\z")))) {
            var hints = fields[0].Split('-');
            preferredCategory = int.Parse(hints[1]);
            if (hints.Length == 3) preferredTab = int.Parse(hints[2]);
            fields[0] = hints[0];
        }
        if (fields.Length >= 2 && fields.Length <= 8 && (fields[0] == "menu" || fields[0] == "locate")) {
            Require(pageBudget == 0);
            bool locate = fields[0] == "locate";
            int at = 2;
            string preferred = at < fields.Length && !fields[at].StartsWith("@",StringComparison.Ordinal)
                ? fields[at++] : null;
            Require(preferred == null || MenuNames.Parents.Contains(preferred) || preferred == "file");
            if (at < fields.Length) {
                Require(Regex.IsMatch(fields[at],@"\A@[a-f0-9]{32}\z"));
                menuScope = Encoding.ASCII.GetBytes(fields[at++].Substring(1));
                settingsOrder = fields.Skip(at).ToArray();
                Require(settingsOrder.Length <= 4 && settingsOrder.All(s => OpaqueSegment.IsMatch(s)) &&
                        settingsOrder.Distinct().Count() == settingsOrder.Length);
            }
            Require(!kicad && !audacity && owner == IntPtr.Zero &&
                    Regex.IsMatch(fields[1],locate ? @"\A[1-8]\z" : @"\A[2-8]\z"));
            remaining = int.Parse(fields[1]);
            int limit = remaining;
            string status = OpenPreferences(locate,preferred);
            return combined ? Handoff(status,limit,locate) : status;
        }
        if (fields[0] == "audio") {
            readAudio = true;
            fields[0] = "pair";
        }
        if (fields[0] == "control" || fields[0] == "pair") {
            Require(!kicad && !audacity && fields.Length == (fields[0] == "pair" ? 4 : 3));
            controlOnly = true;
            fields[0] = "discover";
        }
        Require(fields.Length >= 3 && fields.Length <= 7 &&
                (fields[0] == "tree" || (fields[0] == "discover" && fields.Length <= 6)) &&
                Regex.IsMatch(fields[1],@"\A[1-8]\z"));
        remaining = int.Parse(fields[1]);
        if (combined) {
            // Literal paths require a successful transfer to an owned dialog.
            // A locate miss on the original window only permits discovery.
            Require(remaining == pageBudget && (fields[0] == "discover" ||
                    (owner != IntPtr.Zero && pageBudget > 0 && fields.Length >= 4 &&
                     fields.Length - 2 <= remaining)));
        }
        if (controlOnly) {
            var groups = fields.Skip(2).Select(field => field.Split(':')).ToArray();
            Require(groups.All(group => group.Length <= 4));
            controlNames = groups.Select(group => group.Select(Label).ToArray()).ToArray();
            if (readAudio) {
                Require(controlNames[0].SequenceEqual(RateLabels) && controlNames[1].SequenceEqual(BufferLabels));
            }
            var names = controlNames.SelectMany(group => group).ToArray();
            Require(names.Distinct().Count() == names.Length && !names.Any(s => SensitiveBranch.IsMatch(s)));
            labels = controlNames.Select(group => group[0]).ToArray();
        } else labels = fields.Skip(2).Select(Label).ToArray();
        if (audacity) {
            Require(fields[0] == "tree" && labels.Length == 1 && remaining <= 3);
            if (labels[0] == "import export") labels[0] = "import / export";
        }
        // Invalid handoffs must still report a changed request. Only a
        // validated same-window search can find an unsupported first layout.
        if (existingSurface) failure = "unavailable";
        if (fields[0] == "discover") return Discover();
        ids = new string[labels.Length];
        return Follow();
    }

    static string Follow()
    {
        bool lazy = false;
        for (int i = 0; i < labels.Length; ++i) {
            long deadline = age.ElapsedMilliseconds + (lazy ? 1050 : 0);
            var target = Read(i);
            while (target == null && age.ElapsedMilliseconds < deadline) {
                Require(!stop.WaitOne(45),"interrupted");
                target = Read(i);
            }
            Require(target != null,"missing");
            lazy = !target.done;
            if (lazy) Move(target,i);
            else if (wanted == null) AwaitBranch(target,i);
            if (i == labels.Length - 1) {
                if (lazy) return "opened";
                failure = "changed";
                Require(!stop.WaitOne(45),"interrupted");
                Require(Read(i).done);
                if (wanted != null) ConfirmSearch(true);
                return "present";
            }
        }
        throw new InvalidOperationException();
    }

    static int Main(string[] args)
    {
        string reply;
        try {
            bool standby = args.Length == 1 && args[0] == "standby";
            string firstMode = null;
            if (standby) {
                // No target lookup or UIA work before a fresh foreground grant.
                Console.WriteLine("ready");
                Console.Out.Flush();
                string grant = Console.ReadLine();
                if (grant == null) return 0;
                if (grant.StartsWith("locate ",StringComparison.Ordinal)) firstMode = "locate";
                else if (grant.StartsWith("menu ",StringComparison.Ordinal)) firstMode = "menu";
                else if (grant.StartsWith("control ",StringComparison.Ordinal)) firstMode = "control";
                else if (grant.StartsWith("pair ",StringComparison.Ordinal)) firstMode = "pair";
                // Branch navigation has no settings handoff. Navigate checks
                // the command against this exact mode before reading labels.
                else if (grant.StartsWith("branches ",StringComparison.Ordinal)) firstMode = "branches";
                else if (grant.StartsWith("seek ",StringComparison.Ordinal)) firstMode = "seek";
                else if (grant.StartsWith("containing ",StringComparison.Ordinal)) firstMode = "containing";
                else if (grant.StartsWith("checkmenu ",StringComparison.Ordinal)) firstMode = "checkmenu";
                else if (grant.StartsWith("inspectmark ",StringComparison.Ordinal)) firstMode = "inspectmark";
                if (firstMode != null) grant = grant.Substring(firstMode.Length + 1);
                Require(Regex.IsMatch(grant,@"\A[1-9][0-9]{0,9} [1-9][0-9]{0,18} [a-f0-9]{32}\z"));
                args = grant.Split(' ');
                age.Restart();
            }
            bool menuPath = !standby && args.Length == 4 &&
                (args[3] == "branches" || args[3] == "seek" || args[3] == "containing" || args[3] == "checkmenu" ||
                 args[3] == "inspectmark" || args[3] == "setmark");
            if (menuPath) firstMode = args[3];
            kicad = args.Length == 4 && args[3] == "preferences";
            bool timing = args.Length == 4 && args[3] == "audtiming";
            audacity = timing || (args.Length == 4 && args[3] == "audacity");
            combined = firstMode == "menu" || firstMode == "locate" || (args.Length == 4 && args[3] == "settings");
            Require((args.Length == 3 || kicad || audacity || combined || menuPath) &&
                    Regex.IsMatch(args[2],@"\A[a-f0-9]{32}\z"));
            Require(SetProcessDpiAwarenessContext(new IntPtr(-4)));
            window = new IntPtr(long.Parse(args[1]));
            owner = GetWindow(window,4);
            if (firstMode != null) Require(owner == IntPtr.Zero);
            else if (standby) Require(owner != IntPtr.Zero && !IsWindowEnabled(owner) && GetWindow(owner,6) == window);
            int pid;
            thread = GetWindowThreadProcessId(window,out pid);
            Require(window != IntPtr.Zero && thread != 0 && pid == int.Parse(args[0]));
            using (app = Process.GetProcessById(pid))
            using (stop = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + args[2],EventWaitHandleRights.Synchronize)) {
                Require(app.SessionId == Process.GetCurrentProcess().SessionId);
                started = app.StartTime.Ticks;
                try { reply = Navigate(firstMode: firstMode); }
                finally { ClearPointer(); }
                if (audacity && (reply == "opened" || reply == "present")) {
                    Check();
                    var title = new StringBuilder(96);
                    Require(GetWindowText(window,title,title.Capacity) > 0 && String.Equals(
                        title.ToString(),"Preferences: " + labels[0],StringComparison.OrdinalIgnoreCase),"changed");
                    if (timing) {
                        failure = "changed";
                        IntPtr[] before, after;
                        string sample = AudioSnapshot(out before);
                        Pause(65);
                        Require(sample == AudioSnapshot(out after) && before.SequenceEqual(after));
                        Check();
                        reply += " timing " + sample;
                    }
                }
            }
        } catch (Exception) { reply = pending ? "uncertain" : failure; }
        Console.WriteLine(reply);
        Console.Out.Flush();
        return 0;
    }
}
