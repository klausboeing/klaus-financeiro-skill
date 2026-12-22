"""Localiza a fonte DejaVu Sans em Linux, macOS ou Windows (ou FINANCEIRO_FONTE_DIR)."""
import glob, os

_DIRS = [os.environ.get('FINANCEIRO_FONTE_DIR', ''),
         '/usr/share/fonts/truetype/dejavu', '/usr/share/fonts/dejavu', '/usr/share/fonts/TTF',
         '/Library/Fonts', os.path.expanduser('~/Library/Fonts'),
         'C:/Windows/Fonts']


def caminho(negrito=False):
    nome = 'DejaVuSans-Bold.ttf' if negrito else 'DejaVuSans.ttf'
    for d in _DIRS:
        if d and os.path.exists(os.path.join(d, nome)): return os.path.join(d, nome)
    for d in _DIRS:
        if not d: continue
        achados = glob.glob(os.path.join(d, '**', nome), recursive=True)
        if achados: return achados[0]
    for alt in (['Arial Bold.ttf', 'arialbd.ttf'] if negrito else ['Arial.ttf', 'arial.ttf']):
        for d in _DIRS:
            if d and os.path.exists(os.path.join(d, alt)): return os.path.join(d, alt)
    raise FileNotFoundError('Fonte DejaVu Sans não encontrada. Instale fonts-dejavu ou defina FINANCEIRO_FONTE_DIR.')
