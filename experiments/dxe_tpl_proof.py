"""Host-only Mu DXE callback priority test. No firmware image, payload, tablet, or network."""
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

MU = 'cfb93724a06ff86ff5ba971413368a7809ee42a5'
TPL_PATH = 'MdeModulePkg/Core/Dxe/Event/Tpl.c'
SPEC_PATH = 'MdePkg/Include/Uefi/UefiSpec.h'

# Only the Mu priority functions are taken from source. The interrupt controller,
# pending bits, and timer dispatch are host stand-ins, not real hardware or DXE.
PREAMBLE = r"""
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#define EFIAPI
#define IN
#define VOID void
#define TRUE 1
#define FALSE 0
#define UINTN uint64_t
#define ASSERT(x) assert(x)
#define DEBUG(x) ((void)0)
#define VALID_TPL(x) ((x) <= TPL_HIGH_LEVEL)
typedef UINTN EFI_TPL;
static EFI_TPL gEfiCurrentTpl = TPL_APPLICATION;
static UINTN gEventPending;
static int irqs_enabled = 1, timer_checks, callbacks;
static void CoreSetInterruptState(int x) { irqs_enabled = x; }
static unsigned HighBitSet64(uint64_t value) {
    assert(value != 0);
    return 63u - (unsigned)__builtin_clzll(value);
}
static void CoreDispatchEventNotifies(EFI_TPL level) {
    assert(irqs_enabled);
    assert(gEventPending & (UINT64_C(1) << level));
    gEventPending &= ~(UINT64_C(1) << level);
    if (level == TPL_HIGH_LEVEL-1) {
        ++timer_checks;
        /* Model an expired timer causing a TPL_CALLBACK signal. */
        gEventPending |= UINT64_C(1) << TPL_CALLBACK;
    } else {
        assert(level == TPL_CALLBACK);
        ++callbacks;
    }
}
"""

TEST = r"""
int main(void) {
    const EFI_TPL levels[] = {TPL_APPLICATION, TPL_CALLBACK, TPL_NOTIFY};
    for (unsigned i = 0; i < sizeof(levels) / sizeof(levels[0]); ++i) {
        assert(gEfiCurrentTpl == TPL_APPLICATION && irqs_enabled && !gEventPending);
        timer_checks = callbacks = 0;
        EFI_TPL base = CoreRaiseTpl(levels[i]);
        assert(irqs_enabled);
        EFI_TPL interrupted = CoreRaiseTpl(TPL_HIGH_LEVEL);
        assert(!irqs_enabled && interrupted == levels[i]);
        gEventPending |= UINT64_C(1) << (TPL_HIGH_LEVEL-1);
        CoreRestoreTpl(interrupted);
        assert(timer_checks == 1 && irqs_enabled && gEfiCurrentTpl == interrupted);
        int due_now = callbacks, queued = !!(gEventPending & (UINT64_C(1) << TPL_CALLBACK));
        assert(due_now == (interrupted == TPL_APPLICATION));
        assert(queued == !due_now);
        CoreRestoreTpl(base);
        assert(timer_checks == 1 && callbacks == 1 && gEventPending == 0);
        printf("%u %d %d %d %d\n", (unsigned)interrupted, timer_checks, due_now, queued, callbacks);
    }
    return 0;
}
"""

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mu', type=Path, required=True, help='Local Mu Basecore checkout with the pinned commit')
    args = parser.parse_args()
    def source(name):
        return subprocess.check_output(['git','-C',str(args.mu),'show',MU+':'+name])
    tpl, spec = source(TPL_PATH), source(SPEC_PATH)
    def sha(data):
        return hashlib.sha256(data).hexdigest()
    if (sha(tpl) != '88c02ea9fe360ccefb16ba9d24c6a54dfa7018a361e8b97cffb5c48415da56fa' or
        sha(spec) != 'b9ae7c3067e372690edef10299288007773496b810982bc5fcf81873dd651325'):
        raise ValueError('Unexpected upstream source')
    definitions = '\n'.join(re.findall(
        r'^#define TPL_(?:APPLICATION|CALLBACK|NOTIFY|HIGH_LEVEL)[ \t]+\d+',
        spec.decode(), re.M))
    # Pinned Tpl.c lines 55–149 contain CoreRaiseTpl and CoreRestoreTpl.
    body = '\n'.join(tpl.decode().splitlines()[54:149])
    src = '\n'.join([definitions, PREAMBLE, body, TEST])
    with tempfile.TemporaryDirectory(prefix='mu-tpl-') as d:
        exe = Path(d) / 'dispatch'
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-O0','-x','c','-','-o',str(exe)],
                       input=src, text=True, check=True)
        rows = subprocess.check_output([str(exe)], text=True).splitlines()
    expected = ['4 1 1 0 1', '8 1 0 1 1', '16 1 0 1 1']
    if rows != expected:
        raise RuntimeError('Unexpected dispatch results: ' + repr(rows))
    keys = ('interrupted_tpl', 'simulated_expiry_checks', 'callback_on_irq_return',
            'callback_pending_on_irq_return', 'total_callbacks_after_restore_to_application')
    print(json.dumps({
        'scope':'Mu priority functions compiled on the host, mocked IRQ and timer event dispatcher',
        'mu_commit':MU, 'tpl_source_sha256':sha(tpl), 'uefi_header_sha256':sha(spec),
        'script_sha256':sha(Path(__file__).read_bytes()),
        'cases':[dict(zip(keys, map(int, row.split()))) for row in rows],
        'firmware_executed':False, 'watchdog_tested':False, 'device_accessed':False
    }, indent=2))

if __name__ == '__main__':
    main()
