"""Recompute and verify an exported project ZIP without starting the browser."""
import argparse
import hashlib
import math
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))

import pipeline
from workspace import restore


def load_json(raw):
    def reject_duplicates(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError('Duplicate JSON field.')
        return result

    def bad_number(value):
        raise ValueError('Non-finite JSON value.')

    def finite(text):
        value = float(text)
        try:
            if not math.isfinite(value) or (not value and Decimal(text)):
                raise ValueError('JSON value is out of range.')
        except InvalidOperation:
            raise ValueError('JSON exponent is out of range.') from None
        return value

    return json.loads(raw, object_pairs_hook=reject_duplicates, parse_constant=bad_number,
                      parse_float=finite)


def verify(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or len(names) > 64:
            raise ValueError('Unexpected or duplicate ZIP members.')
        if sum(file.file_size for file in archive.infolist()) > 512 * 1024**2:
            raise ValueError('The uncompressed archive exceeds the verifier limit of 512 MB.')
        if not {'project.json', 'manifest.json'}.issubset(names):
            raise ValueError('The project or manifest is missing.')
        if archive.getinfo('project.json').file_size > 48 * 1024**2 + 1 or archive.getinfo('manifest.json').file_size > 65536:
            raise ValueError('Unexpected project or manifest size.')
        manifest = load_json(archive.read('manifest.json'))
        if not isinstance(manifest, dict) or set(manifest) != set(names) - {'manifest.json'}:
            raise ValueError('The manifest does not match the file list.')
        for name, expected in manifest.items():
            actual = hashlib.sha256(archive.read(name)).hexdigest()
            if actual != expected:
                raise ValueError('File checksum differs for ' + name)
        project = load_json(archive.read('project.json'))
        # Validate the schema and linked IDs, without importing a project.
        restored = restore(project)
        def check_row(x, y):
            if (type(y.get('normalized')) not in (int, float) or
                    any(x[k] != y.get(k) for k in ('id', 'value', 'unit', 'normalized', 'standard', 'status'))):
                raise ValueError('Inconsistent normalized measurement ' + x['id'])

        for x, y in zip(restored['rows'], project['rows']):
            check_row(x, y)
            if y.get('original') is not None:
                check_row(x['original'], y['original'])
        # A 2.0.1 export predates source decisions. Rebuild that exact
        # historical file set while keeping all new projects on the current
        # rules. Never infer old behavior for an incomplete current archive.
        legacy = (project.get('version') == '2.0.1' and 'paper_reviews' not in project
                  and 'tables/paper-screening.csv' not in manifest)
        outputs = pipeline._files(project, legacy=legacy)
        if not legacy:
            original = load_json(outputs['analysis.json'])
            replay = pipeline.analyze(restored['rows'], restored['sources'], restored.get('paper_reviews'))
            for key in ('included_ids', 'held_ids'):
                if original[key] != replay[key]:
                    raise ValueError('Restoring the source decisions would change the analysis selection.')
        if set(outputs) != set(manifest):
            raise ValueError('Rebuilt file list differs from the manifest.')
        for name, content in outputs.items():
            if hashlib.sha256(content.encode('utf8')).hexdigest() != manifest[name]:
                raise ValueError('Recomputed contents differ for ' + name)
        analysis = load_json(outputs['analysis.json'])
        summary = dict(files=len(outputs), digest=analysis['digest'], included=analysis['included'],
                       groups=len(analysis['groups']), series=len(analysis['pairs']))
        if legacy:
            summary['screening'] = 'Historical 2.0.1 archive. Source decisions were unavailable in that version.'
        else:
            summary['flagged_sources'] = sum(bool(p['reasons']) for p in analysis['screening'])
            summary['withheld'] = analysis['withheld']
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, help='A project ZIP exported from the workbench')
    parser.add_argument('--r', action='store_true', help='Also verify numeric summaries with base R')
    args = parser.parse_args()
    try:
        report = verify(args.archive)
        if args.r:
            subprocess.run(['Rscript', '--vanilla', ROOT / 'R/check_results.R', args.archive.resolve()],
                           check=True, timeout=300)
    except (ValueError, TypeError, KeyError, RecursionError, UnicodeError, OSError, zipfile.BadZipFile,
            subprocess.SubprocessError, RuntimeError, AttributeError) as e:
        parser.error(str(e))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
