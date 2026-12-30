// Read only the UIA ControllerFor relation of an already identified, selected tab.
// The .NET Framework AutomationElement wrapper can return an ArgumentException
// instead of an element array for this property. Use the Windows SDK interfaces.
using System;
using System.Linq;
using System.Runtime.InteropServices;

public static class TabRelation
{
    // Slots follow UIAutomationClient.h, with unused members left uncalled.
    [ComImport, Guid("30cbe57d-d9d0-452a-ab13-7ac5ac4825ee"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Client
    {
        void SkipCompareElements();
        void SkipCompareRuntimeIds();
        void SkipRoot();
        void SkipHandle();
        Element ElementFromPoint(System.Drawing.Point point);
    }

    [ComImport, Guid("d22108aa-8ac5-49a5-837b-37bbb3d7591e"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Element
    {
        void SkipFocus();
        [return: MarshalAs(UnmanagedType.SafeArray, SafeArraySubType=VarEnum.VT_I4)]
        int[] GetRuntimeId();
        void SkipFirst();
        void SkipAll();
        void SkipFirstCache();
        void SkipAllCache();
        void SkipUpdatedCache();
        [return: MarshalAs(UnmanagedType.Struct)]
        object GetCurrentPropertyValue(int property);
    }

    [ComImport, Guid("14314595-b4bc-4055-95f2-58f2e42c9855"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Elements
    {
        int Length();
        Element GetElement(int index);
    }

    const int ProcessId = 30002, ControllerFor = 30104, Selected = 30079;

    static int[] Target(Element tab, int pid)
    {
        var targets = tab.GetCurrentPropertyValue(ControllerFor) as Elements;
        if (targets == null || targets.Length() != 1) return null;
        var target = targets.GetElement(0);
        if (!Object.Equals(target.GetCurrentPropertyValue(ProcessId), pid)) return null;
        var id = target.GetRuntimeId();
        return id != null && id.Length != 0 ? id : null;
    }

    public static int[] Panel(int pid, int[] expected, int x, int y, out Func<bool> unchanged)
    {
        unchanged = null;
        try
        {
            var type = Type.GetTypeFromCLSID(new Guid("ff48dba4-60ef-4201-aa87-54103eef594e"));
            var client = (Client)Activator.CreateInstance(type);
            var tab = client.ElementFromPoint(new System.Drawing.Point(x, y));
            if (!Object.Equals(tab.GetCurrentPropertyValue(ProcessId), pid) ||
                !expected.SequenceEqual(tab.GetRuntimeId())) return null;
            var id = Target(tab, pid);
            if (id == null) return null;
            // Keep just this tab reference for the lifetime of the hint. This
            // check can revoke the hint but can never extend its lifetime.
            unchanged = delegate {
                if (!Object.Equals(tab.GetCurrentPropertyValue(Selected), true)) return false;
                var live = Target(tab, pid);
                return live != null && id.SequenceEqual(live);
            };
            return id;
        }
        catch (Exception) { return null; }
    }
}
