// Narrow COM projection of Windows UIAutomationCore.dll. The managed WPF
// wrapper has no IUIAutomation2.AutoSetFocus. Disable it on our own client
// so an action does not try to activate a browser or edit box. Use the
// legacy accessibility pattern only after checking the UIA runtime identity.
using System;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Automation;

#if EDITOR_NAV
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
        void _VtblGap3_34();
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
        void _VtblGap3_9();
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
        void _VtblGap1_1();
        void DoDefaultAction();
        void SetValue([MarshalAs(UnmanagedType.LPWStr)] string value);
    }

    static IAutomation2 PassiveClient()
    {
        var cls = Type.GetTypeFromCLSID(new Guid("e22ad333-b25f-460c-83d0-0581107395c9"), true);
        var api = (IAutomation2)Activator.CreateInstance(cls);
        api.PutAutoSetFocus(0);
        Require(api.GetAutoSetFocus() == 0);
        return api;
    }

#if EDITOR_NAV
    static ILegacyAccessible DefaultAction(AutomationElement item)
    {
        var api = PassiveClient();
        var id = api.CreatePropertyCondition(AutomationElement.RuntimeIdProperty.Id, item.GetRuntimeId());
        var matches = api.ElementFromHandle(root).FindAll((int)TreeScope.Descendants, id);
        Require(matches.Length() == 1);
        return PassiveWriter(matches, 0, item);
    }
#else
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
}
