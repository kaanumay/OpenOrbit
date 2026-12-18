// Writing a reference into a field of a game object. The interop setters (Il2CppInterop 1.5.3: IL2CPP.FieldWriteWbarrierStub) store the pointer
// without telling the game's garbage collector, which runs incrementally (boot.config: gc-max-time-slice): an object stored into one that was
// already scanned can be freed while it is in use. For objects that only the changed field keeps alive, the game's own barrier is used.
using System;
using Il2CppInterop.Runtime;
using Il2CppInterop.Runtime.InteropTypes;

namespace OpenOrbit;

static class GameField
{
    internal static void Set(Il2CppObjectBase obj, string field, Il2CppObjectBase value) => Set(obj, field, value?.Pointer ?? IntPtr.Zero);

    internal static void Set(Il2CppObjectBase obj, string field, string value) => Set(obj, field, IL2CPP.ManagedStringToIl2Cpp(value));

    static void Set(Il2CppObjectBase obj, string field, IntPtr value)
    {
        IntPtr o = obj.Pointer, info = IL2CPP.GetIl2CppField(IL2CPP.il2cpp_object_get_class(o), field);
        if (info == IntPtr.Zero)
            throw new MissingFieldException(obj.GetType().Name, field);
        IL2CPP.il2cpp_gc_wbarrier_set_field(o, o + (int)IL2CPP.il2cpp_field_get_offset(info), value);
        GC.KeepAlive(obj);
    }
}
