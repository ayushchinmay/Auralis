// Narrow COM projection of Windows UIAutomationCore.dll. The managed WPF
// wrapper has no IUIAutomation2.AutoSetFocus. Disable it on our own client
// so an action does not try to activate a browser or edit box. Use the
// legacy accessibility pattern only after checking the UIA runtime identity.
using System;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Automation;

#if TREE_NAV
static partial class TreeNav
#elif TAB_BRIDGE
sealed partial class TabBridge
#elif EDITOR_NAV
static partial class EditorNav
#else
static partial class BrowserNav
#endif
{
    // Gaps follow uiautomationclient.h, including the inherited IUIAutomation slots.
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("34723aff-0c9d-49d0-9896-7ab52df8cd8a")]
    interface IAutomation2 {
        void _VtblGap1_3();
        IElement ElementFromHandle(IntPtr window);
        void _VtblGap2_16();
        ICondition CreatePropertyCondition(int propertyId, [MarshalAs(UnmanagedType.Struct)] object value);
        ICondition CreatePropertyConditionEx(int propertyId, [MarshalAs(UnmanagedType.Struct)] object value, int flags);
        ICondition CreateAndCondition(ICondition a, ICondition b);
        void _VtblGap3_2();
        ICondition CreateOrCondition(ICondition a, ICondition b);
        void _VtblGap4_29();
        int GetAutoSetFocus();
        void PutAutoSetFocus(int enable);
    }
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("d22108aa-8ac5-49a5-837b-37bbb3d7591e")]
    interface IElement {
        void _VtblGap1_1();
        [return: MarshalAs(UnmanagedType.SafeArray, SafeArraySubType=VarEnum.VT_I4)]
        int[] GetRuntimeId();
        void _VtblGap2_1();
        IElements FindAll(int scope, ICondition condition);
        void _VtblGap3_3();
        [return: MarshalAs(UnmanagedType.Struct)]
        object GetCurrentPropertyValue(int property);
        void _VtblGap4_5();
        [return: MarshalAs(UnmanagedType.IUnknown)]
        object GetCurrentPattern(int patternId);
    }
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("352ffba8-0973-437c-a61f-f64cafd81df9")]
    interface ICondition {}
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("14314595-b4bc-4055-95f2-58f2e42c9855")]
    interface IElements {
        int Length();
        IElement GetElement(int index);
    }
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("828055ad-355b-4435-86d5-3b51c14a9b1b")]
    interface ILegacyAccessible {
#if TREE_NAV || TAB_BRIDGE
        void Select(int flags);
        void DoDefaultAction();
#if TREE_NAV
        void _VtblGap1_2();
        [return: MarshalAs(UnmanagedType.BStr)]
        string CurrentName();
        void _VtblGap2_2();
#else
        void _VtblGap1_5();
#endif
        uint CurrentRole();
#if TREE_NAV
        uint CurrentState();
        void _VtblGap3_3();
        [return: MarshalAs(UnmanagedType.BStr)]
        string CurrentDefaultAction();
#endif
#else
        void _VtblGap1_1();
        void DoDefaultAction();
        void SetValue([MarshalAs(UnmanagedType.LPWStr)] string value);
#endif
    }

    static IAutomation2 PassiveClient()
    {
        var cls = Type.GetTypeFromCLSID(new Guid("e22ad333-b25f-460c-83d0-0581107395c9"), true);
        var api = (IAutomation2)Activator.CreateInstance(cls);
        api.PutAutoSetFocus(0);
        if (api.GetAutoSetFocus() != 0) throw new InvalidOperationException();
        return api;
    }

#if TREE_NAV || TAB_BRIDGE
    static IAutomation2 passiveNavigation;
    const int TakeSelection = 2; // SELFLAG_TAKESELECTION without SELFLAG_TAKEFOCUS

#if TREE_NAV
    static ILegacyAccessible PassiveSelection(AutomationElement item)
    {
        return PassiveSelection(item, window, app.Id, Check, "changed");
    }
#endif

    // UIA SelectionItem.Select can block for seconds on WPF pages. Resolve
    // the same verified navigation row by runtime ID, never by caption.
    static ILegacyAccessible PassiveSelection(AutomationElement item, IntPtr window, int processId,
                                               Action check, string changed)
    {
        check();
        if (item == null || item.Current.FrameworkId != "WPF") return null;
        var type = item.Current.ControlType;
#if TAB_BRIDGE
        Require(type == ControlType.TabItem, changed);
#endif
        bool tree = type == ControlType.TreeItem, list = type == ControlType.ListItem;
        if ((!tree && !list && type != ControlType.TabItem) ||
            item.Current.ClassName != (tree ? "TreeViewItem" : list ? "ListBoxItem" : "TabItem"))
            return null;
        const int LegacyIAccessiblePatternId = 10018;
        const uint ListItem = 0x22, OutlineItem = 0x24, PageTab = 0x25;
        var node = PassiveNode(item, window, processId, check, changed);
        var result = (ILegacyAccessible)node.GetCurrentPattern(LegacyIAccessiblePatternId);
        if (result == null) return null;
        Require(result.CurrentRole() == (tree ? OutlineItem : list ? ListItem : PageTab), changed);
        check();
        return result;
    }

    static IElement PassiveNode(AutomationElement item, IntPtr window, int processId, Action check, string changed)
    {
        if (passiveNavigation == null) passiveNavigation = PassiveClient();
        var api = passiveNavigation;
        // Map only the raw ancestor chain. Never search through a document
        // or enumerate an unrelated subtree to find the selected control.
        var path = new System.Collections.Generic.Stack<int[]>();
        var root = AutomationElement.FromHandle(window);
        for (var part = item; !Automation.Compare(part,root); ) {
            check();
            Require(path.Count < 48 && part.Current.ProcessId == processId && !part.Current.IsPassword, changed);
            path.Push(part.GetRuntimeId());
            part = TreeWalker.RawViewWalker.GetParent(part);
            Require(part != null, changed);
        }
        var node = api.ElementFromHandle(window);
        Require(path.Count > 0 && node.GetRuntimeId().SequenceEqual(root.GetRuntimeId()), changed);
        foreach (var target in path) {
            check();
            var id = api.CreatePropertyCondition(AutomationElement.RuntimeIdProperty.Id, target);
            var matches = node.FindAll((int)TreeScope.Children, id);
            Require(matches.Length() == 1, changed);
            node = matches.GetElement(0);
            Require(node.GetRuntimeId().SequenceEqual(target), changed);
        }
        check();
        return node;
    }
#else
    static ILegacyAccessible DefaultAction(AutomationElement item)
    {
        var api = PassiveClient();
        var id = api.CreatePropertyCondition(AutomationElement.RuntimeIdProperty.Id, item.GetRuntimeId());
        var matches = api.ElementFromHandle(root).FindAll((int)TreeScope.Descendants, id);
        Require(matches.Length() == 1);
        return PassiveWriter(matches, 0, item);
    }

#if !EDITOR_NAV

    static IElements PassiveEdits(Grid grid)
    {
        var api = PassiveClient();
        var table = api.CreatePropertyCondition(AutomationElement.AutomationIdProperty.Id, "puzzle_grid");
        var tables = api.ElementFromHandle(root).FindAll((int)TreeScope.Descendants, table);
        Require(tables.Length() == 1);
        var board = tables.GetElement(0);
        Require(board.GetRuntimeId().SequenceEqual(grid.tableId));
        var edit = api.CreatePropertyCondition(AutomationElement.ControlTypeProperty.Id, ControlType.Edit.Id);
        var entries = board.FindAll((int)TreeScope.Descendants, edit);
        Require(entries.Length() == 81);
        return entries;
    }
#endif

    static ILegacyAccessible PassiveWriter(IElements entries, int index, AutomationElement field)
    {
        var node = entries.GetElement(index);
        Require(node.GetRuntimeId().SequenceEqual(field.GetRuntimeId()));
        const int LegacyIAccessiblePatternId = 10018;
        var writer = (ILegacyAccessible)node.GetCurrentPattern(LegacyIAccessiblePatternId);
        Require(writer != null);
        return writer;
    }
#endif
}
