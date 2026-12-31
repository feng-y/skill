"""Local end-to-end feedback cycle and synthetic remote-receipt controls."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tarfile
import tempfile
import time


SOURCE = r"""
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
  if (argc != 2) return 2;
  if (!strcmp(argv[1], "ut")) { puts("2+3=5"); return 2+3 != 5; }
  if (!strcmp(argv[1], "serve")) {
    char buf[32];
    while (fgets(buf, sizeof(buf), stdin)) {
      if (!strcmp(buf, "probe\n")) puts("result=5");
      else if (!strcmp(buf, "quit\n")) return 0;
      else puts("invalid");
    }
    return 3;
  }
  return 2;
}
"""


def require(value, reason):
    if not value:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_cycle(reuse, variant='normal'):
    cc = shutil.which('cc')
    require(cc, 'local compiler missing')
    # Fresh directory every arm. Same source, flags, executable build ID.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = root / 'app.c'
        src.write_text(SOURCE)
        build = root / 'app'
        source_id = digest(src)
        compiler = subprocess.check_output([cc, '--version'], text=True).splitlines()[0]
        records, evidence = [], {}
        completed_work = {'compile': 0, 'package': 0, 'ut': 0, 'service': 0, 'readback': 0}

        def stage(name, action):
            start = time.perf_counter_ns()
            result = action()
            records.append({'stage': name, 'ns': time.perf_counter_ns() - start})
            return result

        def compile_app():
            subprocess.run([cc, '-O2', str(src), '-o', str(build)], check=True,
                           capture_output=True, timeout=15)
            completed_work['compile'] += 1
            return digest(build)

        def receipt_valid(expected):
            require(digest(src) == source_id and digest(build) == expected,
                    'stale artifact/source')

        def package_app():
            path = root / 'bundle.tar'
            with tarfile.open(path, 'w') as tar:
                tar.add(build, arcname='app')
            with tarfile.open(path) as tar:
                require(hashlib.sha256(tar.extractfile('app').read()).hexdigest() == artifact,
                        'package contents drift')
            completed_work['package'] += 1

        def verify_ut():
            output = subprocess.check_output([str(build), 'ut'], text=True, timeout=5)
            require(output.strip() == '2+3=5', 'UT result mismatch')
            completed_work['ut'] += 1
            evidence['ut'] = output.strip()

        def verify_service():
            probe = subprocess.run([str(build), 'serve'], input='probe\nwrong\nquit\n',
                                   text=True, capture_output=True, check=True, timeout=5)
            require(probe.stdout.splitlines() == ['result=5', 'invalid'], 'service path failed')
            completed_work['service'] += 2
            evidence['service'] = probe.stdout.splitlines()

        def readback():
            path = root / 'evidence.json'
            payload = {'source': source_id, 'artifact': artifact,
                       'results': evidence, 'work': completed_work}
            path.write_text(json.dumps(payload))
            read = json.loads(path.read_text())
            require(read['source'] == source_id and read['artifact'] == digest(build)
                    and read['results'] == evidence, 'evidence receipt drift')
            completed_work['readback'] += 1

        start = time.perf_counter_ns()
        artifact = stage('compile', compile_app)
        stage('package+contents', package_app)
        stage('UT', verify_ut)
        if reuse:
            if variant == 'stale':
                src.write_text(SOURCE + '\n/* changed source */')
            stage('reuse+identity', lambda: receipt_valid(artifact))
        else:
            rebuilt = stage('compile_duplicate', compile_app)
            require(rebuilt == artifact, 'rebuild differs from package')
        if variant != 'skip':
            stage('service_interaction', verify_service)
        stage('evidence_write_read', readback)
        require(completed_work == {'compile': 1 if reuse else 2, 'package': 1,
                                   'ut': 1, 'service': 2, 'readback': 1},
                'missing actual work')
        return {'elapsed_ns': time.perf_counter_ns() - start,
                'compiler': compiler, 'source_sha256': source_id, 'flags': '-O2',
                'artifact_sha256': artifact, 'work': completed_work,
                'output': evidence, 'stages': records}


def remote_path(expected_sha, jobs):
    # Synthetic platform records, deliberately NOT a real GitLab adapter.
    required = {'platform_build': (), 'package': ('platform_build',),
                'pipeline_ut': ('platform_build',),
                'artifact_ready': ('package', 'pipeline_ut')}
    require(set(jobs) == set(required), 'missing platform evidence')
    for name, deps in required.items():
        j = jobs[name]
        require(j['sha'] == expected_sha, 'stale SHA')
        require(j['status'] == 'success', 'missing/skipped/failed job')
        require(type(j['work']) is int and j['work'] > 0, 'zero work')
        require(0 <= j['queued'] <= j['started'] <= j['ended'], 'event order')
        require(all(jobs[d]['ended'] <= j['queued'] for d in deps), 'dependency order')
    return {'end_to_end': jobs['artifact_ready']['ended'],
            'per_job_wait_run': {n: [j['started'] - j['queued'], j['ended'] - j['started']]
                                 for n, j in jobs.items()}}


def fails(function, expected):
    try:
        function()
    except ValueError as error:
        require(expected in str(error), 'unrelated failure')
        return str(error)
    raise ValueError('negative control survived: ' + expected)


def main():
    # Exclude warmup, retain all raw samples, no product speed threshold.
    run_cycle(False)
    run_cycle(True)
    samples = {'A': [], 'B': []}
    for label in 'ABBA' * 4:
        samples[label].append(run_cycle(label == 'B'))
    a, b = samples['A'][0], samples['B'][0]
    for row in samples['A'] + samples['B']:
        require(row['output'] == a['output'] and row['source_sha256'] == a['source_sha256']
                and row['artifact_sha256'] == a['artifact_sha256']
                and row['compiler'] == a['compiler'] and row['flags'] == a['flags'],
                'noncomparable sample')
    # Platform queue vs execution vs dependency/artifact readiness, milliseconds.
    job = lambda q, s, e: {'sha': 'candidate', 'status': 'success', 'work': 1,
                         'queued': q, 'started': s, 'ended': e}
    jobs = {'platform_build': job(0, 11, 18), 'package': job(18, 19, 21),
            'pipeline_ut': job(18, 25, 35), 'artifact_ready': job(35, 37, 39)}
    faults = {}
    for name, change, reason in (
            ('old_sha', {'sha': 'old'}, 'stale SHA'),
            ('skipped', {'status': 'skipped'}, 'missing/skipped/failed'),
            ('failed', {'status': 'failed'}, 'missing/skipped/failed'),
            ('no_work', {'work': 0}, 'zero work'),
            ('wrong_order', {'queued': 0}, 'dependency order')):
        changed = dict(jobs, artifact_ready=dict(jobs['artifact_ready'], **change))
        faults[name] = fails(lambda: remote_path('candidate', changed), reason)
    faults['missing'] = fails(lambda: remote_path('candidate', {k: v for k, v in jobs.items()
                                                              if k != 'pipeline_ut'}),
                              'missing platform evidence')
    data = {'samples': samples,
            'median_ns': {arm: statistics.median(x['elapsed_ns'] for x in rows)
                          for arm, rows in samples.items()},
            'local_faults': {
                'stale_source': fails(lambda: run_cycle(True, 'stale'), 'stale artifact/source'),
                'skip_service': fails(lambda: run_cycle(True, 'skip'), 'missing actual work')},
            'remote_synthetic': {'valid': remote_path('candidate', jobs), 'faults': faults}}
    print(json.dumps(data, indent=2))
    print('FEEDBACK_CYCLE_CONTROLS_PASS')


if __name__ == '__main__':
    main()
