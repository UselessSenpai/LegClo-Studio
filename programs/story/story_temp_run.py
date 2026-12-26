"""Studio-Rendern wie Watch: je Szene ein temporaerer Export (umgewandelte Spieldateien frisch aus resource, Ablaufplan, Teile), danach geloescht.
Grund (16.12.): der dauerhafte Export enthaelt falsch dekodierte BC7-Texturen; frisch aus resource stimmt mit zwei unabhaengigen Decodern ueberein.
Aufruf wie story_build: python story_temp_run.py <szene.evsc> <ziel.mp4> --root <Projekt> --resource <resource> [weitere story_build-Optionen]
Skript: aus resource\\adv\\scenario\\<name>.evsc.bytes (wie Watch); fehlt das Buendel dort, das uebergebene Skript (Meldung im Protokoll)."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import utf8fix  # noqa
import temp_folder; temp_folder.activate()


def main():
    szene, ziel, rest = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
    res = rest[rest.index('--resource') + 1] if '--resource' in rest else ''
    name = szene.name.split('.')[0]
    arbeit = Path(tempfile.mkdtemp(prefix='legeclo_studio_')); code = 1
    try:
        skript = szene
        src = Path(res) / 'adv' / 'scenario' / (name + '.evsc.bytes') if res else None
        if src is not None and src.is_file():
            from adv_text_english import text_von_buendel
            e, o, t, data = text_von_buendel(src)
            if o is None: print('%s: no TextAsset in the bundle - no clip' % name, flush=True); sys.exit(3)
            skript = arbeit / 'Export' / 'Text' / 'adv' / 'scenario' / (name + '.evsc'); skript.parent.mkdir(parents=True, exist_ok=True); skript.write_bytes(data)
            print('Script from resource: %s' % src, flush=True)
        else:
            print('Note: no script bundle in resource for %s - using %s' % (name, szene), flush=True)
        env = dict(os.environ); (arbeit / 'tmp').mkdir(exist_ok=True); env['TEMP'] = env['TMP'] = str(arbeit / 'tmp')
        code = subprocess.run([sys.executable, '-u', str(HERE / 'story_build.py'), str(skript), ziel, '--export', str(arbeit / 'Export')] + rest, env=env).returncode
    finally:
        shutil.rmtree(arbeit, ignore_errors=True)
    sys.exit(code)


if __name__ == '__main__':
    main()
