"""Checks a built app's own engine the way a build uses it, with no game: run by the app itself, as it runs the build's scripts
(app.py: given a .py file, it runs it), so its Python, its paths and its environment are the ones a build gets:

    "<app>/3Dii U Builder" tools/linux/smoke_appimage.py <scratch folder>
    ./3Dii_U_Builder-<version>-x86_64.AppImage tools/linux/smoke_appimage.py <scratch folder>

1. the shader generator and CafeGLSL: the shaders every game gets, made from no logs, compiled and held to the GPU's rules (build3ds.py)
2. devkitPPC, wut and elf2rpl: a Wii U program compiled, linked and made an RPX
3. the paths the link gives the linker, from a work folder reached through a link (Fedora Atomic and Bazzite's /home is /var/home)
.github/workflows/appimage.yml runs it on each AppImage it builds."""
import os
import subprocess
import sys

root = os.environ.get('THREEDII_ROOT', '')
if not os.path.isfile(os.path.join(root, 'tools', 'win', 'build3ds.py')):
    sys.exit(f'run this with the app, which sets THREEDII_ROOT to its engine (it is {root!r})')
sys.path.insert(0, os.path.join(root, 'tools', 'win'))
import build3ds as b3  # noqa: E402

tmp = os.path.abspath(sys.argv[1])
os.makedirs(tmp, exist_ok=True)
b3.WORK = tmp + '/work'
print('engine:', root, flush=True)

# 1. shaders
shadergen = os.environ.get('THREEDII_SHADERGEN') or sys.exit('no THREEDII_SHADERGEN: not the standalone app')
empty, logs, out = tmp + '/no_pipelines.bin', tmp + '/shader_logs', tmp + '/shaders'
os.makedirs(logs, exist_ok=True)
os.makedirs(out, exist_ok=True)
open(empty, 'wb').close()
r = subprocess.run([shadergen, empty, logs, out, '-'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
print(r.stdout.strip()[-400:], flush=True)
if r.returncode:
    sys.exit('shadergen failed')
b3.compile_shaders(out, 2)  # exits on a compiler failure or a program a real GPU won't take

# 2. a Wii U program
c = tmp + '/hello.c'
with open(c, 'w') as f:
    f.write('#include <coreinit/time.h>\nint main(int argc, char **argv) { return (int)(OSGetTime() & 1); }\n')
elf, rpx = tmp + '/hello.elf', tmp + '/hello.rpx'
for argv in ([b3.BIN + 'gcc' + b3.EXE, '-mcpu=750', '-meabi', '-mhard-float', '-D__WIIU__', '-D__WUT__', '-isystem', b3.WUT + '/include',
              f'-specs={b3.WUT}/share/wut.specs', c, f'-L{b3.WUT}/lib', '-lwut', '-o', elf],
             ['elf2rpl' + b3.EXE, elf, rpx]):
    r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        sys.exit(f'{os.path.basename(argv[0])} failed:\n{r.stdout[-1500:]}')
with open(rpx, 'rb') as f:
    head = f.read(8)
if head[:4] != b'\x7fELF' or head[7] != 0xCA:  # an RPX is an ELF with the Cafe OS ABI
    sys.exit(f'{rpx} is not an RPX')
print(f'devkitPPC {subprocess.run([b3.BIN + "gcc" + b3.EXE, "-dumpversion"], capture_output=True, text=True).stdout.strip()}: '
      f'hello.rpx, {os.path.getsize(rpx)} bytes')
# 3. the link's paths, from a work folder under a symlinked home, to the engine's own libraries (build3ds.work_relative)
real, linked = tmp + '/var/home/me/work', tmp + '/home'
os.makedirs(real, exist_ok=True)
if not os.path.islink(linked):
    os.symlink('var/home', linked)
b3.WORK = linked + '/me/work'
lib = root + '/toolchain/aac_ppc/lib/libavcodec.a'
os.chdir(b3.WORK)
if not os.path.isfile(b3.work_relative(lib)):
    sys.exit(f'from {b3.WORK}, {b3.work_relative(lib)} does not reach {lib}')
print('link paths from a symlinked home: ok')
print('smoke test: ok')
