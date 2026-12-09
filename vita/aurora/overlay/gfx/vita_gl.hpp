// Single include point for OpenGL ES 2 in the Vita backend.
//
// On Vita this is vitaGL (GLES2 + a few vgl* extensions). The same GLES2 code is also built for
// the x86 host test harness (tests/host) against Mesa, which is how the replay, shader generator,
// vertex decoder and texture decoder are checked without a Vita.
#pragma once

#ifdef __vita__
#include <vitaGL.h>
#else
#include <GLES2/gl2.h>
#include <GLES2/gl2ext.h>
#endif

#ifdef __vita__
// --- The enum-size boundary between this port and the prebuilt libvitaGL.a ---------------------
//
// This port compiles with -fno-short-enums ("the game's structs and data layouts assume int-sized
// enums", CMakeLists.txt). libvitaGL.a is built by vdpm with the SDK default, which is
// -fshort-enums. For almost all of the GL API that is harmless, because the types on the boundary
// are typedefs of fixed-width integers: GLenum, GLint, GLboolean, GLsizei, GLuint.
//
// It is NOT harmless for the three entry points that take a bare `enum` BY VALUE. `vglMemType` is
// `typedef enum { ... }` (vitaGL.h:1126), so with -fshort-enums the parameter is a uint8_t and with
// -fno-short-enums it is an int:
//
//    void  *vglAlloc(uint32_t size, vglMemType type);   // vitaGL.h:1163
//    size_t vglMemFree(vglMemType type);                // vitaGL.h:1229
//    size_t vglMemTotal(vglMemType type);               // vitaGL.h:1232
//
// Calling one of them without acknowledging the mismatch is silent: no compiler diagnostic, no link
// error, and because this port passes -Wno-psabi, not even a psABI note.
//
// THIS PORT CALLS NONE OF THE THREE. The assert below pins what our side of the boundary produces,
// so a future change to the enum flags fails here, where the boundary is declared, rather than in a
// corrupted allocation.
//
// It is a guard on our side, NOT a fix for the archive: the mismatch with the prebuilt lib is real,
// latent, and identical under GCC and Clang, because it is a property of how vdpm built the archive.
static_assert(sizeof(vglMemType) == sizeof(int),
              "vglMemType is no longer int-sized. vglAlloc/vglMemFree/vglMemTotal take it BY VALUE "
              "into the prebuilt libvitaGL.a, which was built with -fshort-enums. Either restore "
              "-fno-short-enums, or route those three calls through a wrapper TU compiled with the "
              "SDK's enum size.");
#endif
