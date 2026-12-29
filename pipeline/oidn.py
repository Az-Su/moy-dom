"""Intel Open Image Denoise через ctypes (библиотека идёт вместе с bpy; для фильтра RTLightmap
нужна официальная сборка с GitHub, путь к её lib — в OIDN_LIB)."""
import ctypes as C, glob, os, sys
import numpy as np


def find():
    """сначала официальная сборка из OIDN_LIB, потом та, что лежит рядом с bpy; .so — Linux, .dylib — Mac"""
    import bpy
    r = os.path.dirname(bpy.__file__); D = [os.environ.get('OIDN_LIB') or '-']
    while r != os.path.dirname(r): D.append(r + '/lib'); r = os.path.dirname(r)
    for d in D:
        for n in ('libOpenImageDenoise.so.2*', 'libOpenImageDenoise.2*.dylib'):
            if f := sorted(glob.glob(f'{d}/{n}')): return f[0]
    sys.exit('Шумодав не найден: bash tools/setup.sh')


class Denoiser:
    def __init__(s, threads=0):
        p = find(); L = s.L = C.CDLL(p); V = C.c_void_p
        L.oidnNewDevice.restype = V; L.oidnNewDevice.argtypes = [C.c_int]; L.oidnCommitDevice.argtypes = [V]; L.oidnNewFilter.restype = V; L.oidnNewFilter.argtypes = [V, C.c_char_p]
        L.oidnSetSharedFilterImage.argtypes = [V, C.c_char_p, V, C.c_int, C.c_size_t, C.c_size_t, C.c_size_t, C.c_size_t, C.c_size_t]; L.oidnSetFilterBool.argtypes = [V, C.c_char_p, C.c_bool]; L.oidnSetDeviceInt.argtypes = [V, C.c_char_p, C.c_int]
        L.oidnCommitFilter.argtypes = [V]; L.oidnExecuteFilter.argtypes = [V]; L.oidnReleaseFilter.argtypes = [V]; L.oidnGetDeviceError.argtypes = [V, C.POINTER(C.c_char_p)]; L.oidnGetDeviceError.restype = C.c_int
        s.d = L.oidnNewDevice(1); L.oidnSetDeviceInt(s.d, b'numThreads', threads) if threads else None; L.oidnCommitDevice(s.d); s.kind = b'RTLightmap'
        try: s(np.ones((16, 16, 3), np.float32))
        except RuntimeError: s.kind = b'RT'

    def __call__(s, a, albedo=None, normal=None):
        """albedo и normal — подсказки: по ним фильтр не размывает соседние острова друг в друга"""
        kind = b'RT' if albedo is not None else s.kind
        a = np.ascontiguousarray(a, np.float32); o = np.empty_like(a); h, w = a.shape[:2]; f = s.L.oidnNewFilter(s.d, kind); aux = [(b'albedo', np.ascontiguousarray(albedo, np.float32)), (b'normal', np.ascontiguousarray(normal, np.float32))] if albedo is not None else []
        for n, b in ((b'color', a), (b'output', o), *aux): s.L.oidnSetSharedFilterImage(f, n, b.ctypes.data, 3, w, h, 0, 0, 0)
        if kind == b'RT': s.L.oidnSetFilterBool(f, b'hdr', True)
        if aux: s.L.oidnSetFilterBool(f, b'cleanAux', True)
        s.L.oidnCommitFilter(f); s.L.oidnExecuteFilter(f); m = C.c_char_p()
        if s.L.oidnGetDeviceError(s.d, C.byref(m)): raise RuntimeError(m.value)
        s.L.oidnReleaseFilter(f); return o
