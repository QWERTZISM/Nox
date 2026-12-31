# SPDX-License-Identifier: MIT
"""System liblz4 adapter limited to the small p5 interoperability fixtures."""
import ctypes as c
from ctypes.util import find_library

lib = c.CDLL(find_library("lz4") or "liblz4.so.1")
ptr, size = c.c_void_p, c.c_size_t
ref = c.byref
def bind(name, result, *types):
    f = getattr(lib, name)
    f.argtypes, f.restype = types, result
    return f

class FrameInfo(c.Structure):
    _fields_ = [(k,c.c_int) for k in ("blockSize","mode","checksum","type")] + [
        ("length",c.c_ulonglong),("dictionary",c.c_uint),("blockChecksum",c.c_int)]
class Preferences(c.Structure):
    _fields_ = [("frame",FrameInfo),("level",c.c_int),("flush",c.c_uint),
                ("speed",c.c_uint),("reserved",c.c_uint*3)]

is_error = bind("LZ4F_isError",c.c_uint,size)
def checked(value):
    if is_error(value):
        raise ValueError("liblz4 returned error "+str(value))
    return value

class frame:
    BLOCKSIZE_MAX64KB = 4
    @staticmethod
    def compress(data,content_checksum=False,block_checksum=False,
                 block_linked=True,block_size=4):
        prefs=Preferences()
        prefs.frame=FrameInfo(block_size,int(not block_linked),int(content_checksum),
                              0,len(data),0,int(block_checksum))
        cap=checked(bind("LZ4F_compressFrameBound",size,size,ptr)(len(data),ref(prefs)))
        out=c.create_string_buffer(cap)
        n=checked(bind("LZ4F_compressFrame",size,ptr,size,ptr,size,ptr)(
            out,cap,data,len(data),ref(prefs)))
        return out.raw[:n]
    @staticmethod
    def decompress(data):
        ctx=ptr()
        checked(bind("LZ4F_createDecompressionContext",size,ptr,c.c_uint)(ref(ctx),100))
        try:
            out=c.create_string_buffer(65536)
            n,m=size(len(out)),size(len(data))
            status=checked(bind("LZ4F_decompress",size,ptr,ptr,ptr,ptr,ptr,ptr)(
                ctx,out,ref(n),data,ref(m),None))
            if status or m.value!=len(data):
                raise ValueError("incomplete LZ4 frame")
            return out.raw[:n.value]
        finally:
            bind("LZ4F_freeDecompressionContext",size,ptr)(ctx)
class block:
    @staticmethod
    def decompress(data,uncompressed_size):
        out=c.create_string_buffer(uncompressed_size)
        n=bind("LZ4_decompress_safe",c.c_int,ptr,ptr,c.c_int,c.c_int)(
            data,out,len(data),len(out))
        if n<0:
            raise ValueError("invalid LZ4 block")
        return out.raw[:n]
