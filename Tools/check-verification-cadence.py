#!/usr/bin/env python3
"""Warn where a repository's GitHub Actions workflows depart from the
verification cadence guidance in docs/verification-cadence.md.

The guidance is advisory, so a warning does not fail the run: exit 0 means the
workflows were read, whatever they showed. Exit 1 is a warning under --strict.
Exit 2 means the evaluation is incomplete: a workflow could not be read, or
the observed runs could not be fetched. Run with --help for the options.
"""

import argparse
import fnmatch
import json
import math
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True

JOB_LIMIT_MINUTES = 5
RUN_LIMIT_MINUTES = 15
PULL_REQUEST_EVENTS = ('pull_request', 'pull_request_target')
DEFINITION_OF_DONE = 'docs/work/definition-of-done.md'


class Unreadable(Exception):
    """The workflow uses YAML this reader does not follow."""


# --- A reader for the YAML that workflow files use -------------------------
#
# Workshop's tools run without installed packages, and Python ships no YAML
# parser. This reads block maps and lists, flow lists and maps, block
# scalars, quoted and plain scalars, comments, and anchors with their aliases.
# Anything else raises Unreadable, which the caller reports and exits 2 on:
# a file this reader cannot follow must never look like a file with no faults.

KEY = re.compile(r'''^("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s'"\[\]{}&*!|>#-][^:#]*?|-[^\s:#][^:#]*?):(?:\s+(.*))?$''')


def strip_comment(text):
    quote = None
    for index, char in enumerate(text):
        if quote:
            if char == quote:
                quote = None
        elif char in '"\'' and (index == 0 or text[index - 1] in ' [{,:'):
            quote = char
        elif char == '#' and (index == 0 or text[index - 1] in ' \t'):
            return text[:index].rstrip()
    return text.rstrip()


def unquote(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in '"\'':
        return text[1:-1]
    return text


def split_flow(text):
    parts, depth, quote, start = [], 0, None, 0
    for index, char in enumerate(text):
        if quote:
            if char == quote:
                quote = None
        elif char in '"\'':
            quote = char
        elif char in '[{':
            depth += 1
        elif char in ']}':
            depth -= 1
        elif char == ',' and depth == 0:
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return [part.strip() for part in parts if part.strip()]


class Reader:
    def __init__(self, text):
        self.lines = text.split('\n')
        self.index = 0
        self.anchors = {}

    def peek(self):
        """The next line that carries content, as (indent, content)."""
        while self.index < len(self.lines):
            raw = self.lines[self.index]
            if '\t' in raw[:len(raw) - len(raw.lstrip())]:
                raise Unreadable(f'line {self.index + 1} is indented with a tab')
            content = strip_comment(raw.strip())
            if content and content not in ('---', '...'):
                return len(raw) - len(raw.lstrip(' ')), content
            self.index += 1
        return None, None

    def skip_deeper(self, indent):
        """Consume a block scalar or a continued plain scalar under `indent`."""
        taken = []
        while self.index < len(self.lines):
            raw = self.lines[self.index]
            if raw.strip() and len(raw) - len(raw.lstrip(' ')) <= indent:
                break
            taken.append(raw.strip())
            self.index += 1
        return taken

    def flow(self, text):
        """A flow list or map, joined across the lines it spans."""
        def depth(value):
            level, quote = 0, None
            for char in value:
                if quote:
                    quote = None if char == quote else quote
                elif char in '"\'':
                    quote = char
                elif char in '[{':
                    level += 1
                elif char in ']}':
                    level -= 1
            return level
        while depth(text) > 0:
            if self.index >= len(self.lines):
                raise Unreadable('a flow list or map is never closed')
            text += ' ' + strip_comment(self.lines[self.index].strip())
            self.index += 1
        return self.scalar(text)

    def scalar(self, text):
        if text.startswith('['):
            if not text.endswith(']'):
                raise Unreadable(f'line {self.index}: text follows a flow list')
            return [self.scalar(part) for part in split_flow(text[1:-1])]
        if text.startswith('{'):
            if not text.endswith('}'):
                raise Unreadable(f'line {self.index}: text follows a flow map')
            result = {}
            for part in split_flow(text[1:-1]):
                key, colon, value = part.partition(':')
                if not colon:
                    raise Unreadable(f'line {self.index}: a flow map entry has no value')
                result[unquote(key)] = self.scalar(value.strip())
            return result
        if text.startswith('!'):
            raise Unreadable(f'line {self.index}: a YAML tag')
        return unquote(text)

    def value(self, text, indent):
        """The value that follows a key or a list dash at `indent`."""
        anchor = None
        match = re.match(r'^&(\S+)\s*(.*)$', text)
        if match:
            anchor, text = match.group(1), match.group(2)
        if re.match(r'^\*\S+$', text):
            if text[1:] not in self.anchors:
                raise Unreadable(f'line {self.index}: alias {text} has no anchor above it')
            return self.anchors[text[1:]]
        if text == '':
            next_indent, next_content = self.peek()
            if next_indent is not None and next_indent > indent:
                result = self.node(next_indent)
            elif next_indent == indent and next_content.startswith('-') and \
                    (next_content == '-' or next_content[1] == ' '):
                result = self.sequence(indent)
            else:
                result = None
        elif text[0] in '|>':
            result = '\n'.join(self.skip_deeper(indent))
        else:
            result = self.flow(text) if text[0] in '[{' else self.scalar(text)
            if isinstance(result, str):
                result = ' '.join([result] + [more for more in self.skip_deeper(indent) if more])
        if anchor:
            self.anchors[anchor] = result
        return result

    def node(self, indent):
        _, content = self.peek()
        if content == '-' or content.startswith('- '):
            return self.sequence(indent)
        if content[0] in '[{':
            self.index += 1
            return self.flow(content)
        return self.mapping(indent)

    def mapping(self, indent):
        result = {}
        while True:
            line_indent, content = self.peek()
            if line_indent is None or line_indent < indent:
                return result
            if line_indent > indent:
                raise Unreadable(f'line {self.index + 1} is indented further than its siblings')
            if content == '-' or content.startswith('- '):
                return result
            match = KEY.match(content)
            if not match:
                raise Unreadable(f'line {self.index + 1} is not a `key: value` pair')
            self.index += 1
            result[unquote(match.group(1))] = self.value(match.group(2) or '', indent)

    def sequence(self, indent):
        result = []
        while True:
            line_indent, content = self.peek()
            if line_indent != indent or not (content == '-' or content.startswith('- ')):
                return result
            rest = content[1:].lstrip()
            if rest and KEY.match(rest) and not re.match(r'^[&*]', rest):
                # `- key: value` opens a map whose keys sit where `key` does.
                raw = self.lines[self.index]
                inner = indent + (len(raw.lstrip(' ')) - len(raw.lstrip(' ')[1:].lstrip(' ')))
                self.lines[self.index] = ' ' * inner + raw.lstrip(' ')[1:].lstrip(' ')
                result.append(self.mapping(inner))
            else:
                self.index += 1
                result.append(self.value(rest, indent))


def read_workflow(text):
    reader = Reader(text)
    indent, _ = reader.peek()
    if indent is None:
        raise Unreadable('the file is empty')
    document = reader.node(indent)
    if reader.peek()[0] is not None:
        raise Unreadable(f'line {reader.index + 1} could not be placed in the document')
    if not isinstance(document, dict):
        raise Unreadable('the top level is not a map')
    return document


# --- What a workflow file declares -----------------------------------------

def triggers(document):
    """The workflow's events as {event: configuration or None}."""
    declared = document.get('on', document.get('true'))
    if declared is None:
        raise Unreadable('no `on:` key')
    if isinstance(declared, str):
        return {declared: None}
    if isinstance(declared, list):
        return {str(event): None for event in declared}
    if isinstance(declared, dict):
        return declared
    raise Unreadable('`on:` is neither an event, a list nor a map')


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def matches(patterns, branch):
    return any(fnmatch.fnmatchcase(branch, str(p).replace('**', '*')) for p in patterns)


def pushes_reach(configuration, branch):
    """Whether a `push` trigger fires for a push to `branch`."""
    if not isinstance(configuration, dict):
        return True
    if 'branches' in configuration:
        return matches(as_list(configuration['branches']), branch)
    if 'branches-ignore' in configuration:
        return not matches(as_list(configuration['branches-ignore']), branch)
    return not ('tags' in configuration or 'tags-ignore' in configuration)


PINNED = re.compile(r"""^(?:github\.event_name\s*==\s*(['"])([a-z_]+)\1|(['"])([a-z_]+)\3\s*==\s*github\.event_name)$""")
MARKER = re.compile(r'^\s*#\s*verification-cadence:\s*not verification\s*(?:—|–|-)+\s*\S', re.MULTILINE)


def pinned_event(job):
    """The one event a job's `if:` restricts it to, or None.

    Only a top-level `&&` conjunct of the form `github.event_name == '<event>'`
    is recognised. Anything looser leaves the job unpinned, so it is treated
    as running on every trigger: the rule errs towards warning.
    """
    condition = job.get('if') if isinstance(job, dict) else None
    if not isinstance(condition, str):
        return None
    text = ' '.join(condition.split())
    if text.startswith('${{') and text.endswith('}}'):
        text = text[3:-2].strip()
    conjuncts, depth, quote, start, index = [], 0, None, 0, 0
    while index < len(text):
        character = text[index]
        if quote:
            if character == quote:
                quote = None
        elif character in '\'"':
            quote = character
        elif character == '(':
            depth += 1
        elif character == ')':
            depth -= 1
        elif depth == 0 and text.startswith('||', index):
            return None
        elif depth == 0 and text.startswith('&&', index):
            conjuncts.append(text[start:index])
            start = index + 2
            index += 1
        index += 1
    conjuncts.append(text[start:])
    for conjunct in conjuncts:
        found = PINNED.match(conjunct.strip())
        if found:
            return found.group(2) or found.group(4)
    return None


def off_pull_requests(job):
    """Whether a job's `if:` pins it to an event that is not a pull request."""
    event = pinned_event(job)
    return event is not None and event not in PULL_REQUEST_EVENTS


def default_branch(root, given):
    if given:
        return given
    found = subprocess.run(
        ['git', '-C', str(root), 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD'],
        capture_output=True, text=True)
    if found.returncode == 0 and '/' in found.stdout:
        return found.stdout.strip().split('/', 1)[1]
    return 'main'


def scheduled_section(root):
    """The definition of done's scheduled-verification section, or None."""
    page = root / DEFINITION_OF_DONE
    if not page.is_file():
        return None
    section, inside = [], False
    for line in page.read_text(encoding='utf-8', errors='replace').split('\n'):
        if line.startswith('## '):
            inside = line.strip().lower() == '## scheduled verification'
        elif inside:
            section.append(line)
    return '\n'.join(section)


def check_declared(root, branch):
    """Warnings from the workflow files alone, with the files read."""
    directory = root / '.github' / 'workflows'
    files = sorted(p for p in directory.glob('*') if p.suffix in ('.yml', '.yaml')) \
        if directory.is_dir() else []
    warnings, unreadable, documents, marked = [], [], {}, set()
    for path in files:
        name = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding='utf-8')
            if MARKER.search(text):
                marked.add(name)
            document = read_workflow(text)
            documents[name] = (document, triggers(document))
            if not isinstance(document.get('jobs'), dict):
                raise Unreadable('no `jobs:` map')
        except (Unreadable, UnicodeDecodeError) as problem:
            documents.pop(name, None)
            unreadable.append(f'{name}: {problem}')

    # A workflow that a pull-request workflow calls runs on pull requests too.
    on_pull_request = {name for name, (_, events) in documents.items()
                       if any(event in events for event in PULL_REQUEST_EVENTS)}
    grew = True
    while grew:
        grew = False
        for name in sorted(on_pull_request):
            for job in documents[name][0]['jobs'].values():
                called = job.get('uses') if isinstance(job, dict) else None
                if off_pull_requests(job):
                    continue
                if isinstance(called, str) and called.startswith('./'):
                    target = called[2:].split('@')[0]
                    if target in documents and target not in on_pull_request:
                        on_pull_request.add(target)
                        grew = True

    section = scheduled_section(root)
    for name, (document, events) in documents.items():
        if name in on_pull_request:
            for job_id, job in document['jobs'].items():
                if not isinstance(job, dict) or off_pull_requests(job):
                    continue
                if 'uses' in job:
                    if not str(job['uses']).startswith('./'):
                        warnings.append(
                            f'{name}: pull request job `{job_id}` calls a workflow in another '
                            f'repository; its time limits could not be read')
                    continue
                limit = job.get('timeout-minutes')
                if limit is None:
                    warnings.append(
                        f'{name}: pull request job `{job_id}` sets no `timeout-minutes`; '
                        f'the limit is {JOB_LIMIT_MINUTES}')
                    continue
                try:
                    minutes = float(limit)
                except (TypeError, ValueError):
                    warnings.append(
                        f'{name}: pull request job `{job_id}` takes `timeout-minutes` from an '
                        f'expression, which could not be compared with the limit of {JOB_LIMIT_MINUTES}')
                    continue
                if minutes > JOB_LIMIT_MINUTES:
                    warnings.append(
                        f'{name}: pull request job `{job_id}` sets `timeout-minutes: {limit}`, '
                        f'above the limit of {JOB_LIMIT_MINUTES}')
            if 'push' in events and pushes_reach(events['push'], branch):
                repeated = [job_id for job_id, job in document['jobs'].items()
                            if pinned_event(job) is None]
                if repeated:
                    listed = ', '.join(f'`{job_id}`' for job_id in repeated)
                    warnings.append(
                        f'{name}: runs {"job" if len(repeated) == 1 else "jobs"} {listed} on pull '
                        f'requests and again on pushes to `{branch}`, so a merged pull request '
                        f'is checked twice')
        if 'schedule' in events and name not in marked:
            basename = name.rsplit('/', 1)[1]
            if section is None:
                warnings.append(
                    f'{name}: runs on a schedule, and there is no {DEFINITION_OF_DONE} to declare it')
            elif basename not in section:
                warnings.append(
                    f'{name}: runs on a schedule, and the scheduled verification section of '
                    f'{DEFINITION_OF_DONE} does not name it')
    return len(files), warnings, unreadable


# --- What recent pull request runs actually took ----------------------------

def parse_time(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def fetch_runs(slug, count):
    """Recent completed pull request runs with their jobs, through `gh`."""
    def gh(*arguments):
        done = subprocess.run(['gh', *arguments], capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(done.stderr.strip() or f'gh exited {done.returncode}')
        return json.loads(done.stdout)

    runs = []
    listed = gh('api', '-X', 'GET', f'repos/{slug}/actions/runs',
                '-f', 'event=pull_request', '-f', 'status=completed', '-f', f'per_page={count}')
    for run in listed.get('workflow_runs', [])[:count]:
        jobs = gh('api', f"repos/{slug}/actions/runs/{run['id']}/jobs?per_page=100")
        runs.append({
            'workflow': run.get('name') or run.get('path', ''),
            'run': run['id'],
            'jobs': [
                {'name': job['name'], 'conclusion': job.get('conclusion'),
                 'started_at': job.get('started_at'), 'completed_at': job.get('completed_at')}
                for job in jobs.get('jobs', [])
            ],
        })
    return runs


def repository_slug(root):
    found = subprocess.run(['git', '-C', str(root), 'remote', 'get-url', 'origin'],
                           capture_output=True, text=True)
    match = re.search(r'github\.com[:/]+([^/]+/[^/]+?)(?:\.git)?/?$', found.stdout.strip())
    if found.returncode != 0 or not match:
        raise RuntimeError('the `origin` remote does not name a GitHub repository; pass --repo')
    return match.group(1)


def check_observed(runs):
    """Warnings from the durations of pull request runs, with the count read."""
    slowest, totals = {}, {}
    for run in runs:
        total = 0
        for job in run.get('jobs', []):
            if job.get('conclusion') == 'skipped' or not job.get('started_at') \
                    or not job.get('completed_at'):
                continue
            seconds = (parse_time(job['completed_at']) - parse_time(job['started_at'])).total_seconds()
            if seconds <= 0:
                continue
            total += math.ceil(seconds / 60)
            # Shards of one matrix job are one job for this purpose.
            key = (run['workflow'], re.sub(r'\s*\(.*\)\s*$', '', job['name']) or job['name'])
            entry = slowest.setdefault(key, {'worst': 0.0, 'over': 0, 'seen': 0})
            entry['seen'] += 1
            entry['worst'] = max(entry['worst'], seconds / 60)
            entry['over'] += seconds / 60 > JOB_LIMIT_MINUTES
        if total:
            entry = totals.setdefault(run['workflow'], {'worst': 0, 'over': 0, 'seen': 0})
            entry['seen'] += 1
            entry['worst'] = max(entry['worst'], total)
            entry['over'] += total > RUN_LIMIT_MINUTES
    warnings = []
    for (workflow, job), entry in sorted(slowest.items()):
        if entry['over']:
            warnings.append(
                f'observed: workflow `{workflow}` job `{job}` ran {entry["worst"]:.1f} minutes on a '
                f'pull request, above the limit of {JOB_LIMIT_MINUTES} '
                f'({entry["over"]} of {entry["seen"]} runs of the job were over)')
    for workflow, entry in sorted(totals.items()):
        if entry['over']:
            warnings.append(
                f'observed: workflow `{workflow}` used {entry["worst"]} job minutes on one pull '
                f'request run, above the limit of {RUN_LIMIT_MINUTES} '
                f'({entry["over"]} of {entry["seen"]} runs were over)')
    return sum(entry['seen'] for entry in totals.values()), warnings


def main():
    parser = argparse.ArgumentParser(
        description='Warn where GitHub Actions workflows depart from the verification cadence '
                    'guidance (docs/verification-cadence.md). Exit 0: read, with or without '
                    'warnings. Exit 1: warnings under --strict. Exit 2: evaluation incomplete.')
    parser.add_argument('root', help='the repository to read')
    parser.add_argument('--default-branch', help='default: origin/HEAD, else main')
    parser.add_argument('--observe', type=int, metavar='N', nargs='?', const=20,
                        help='also read the last N completed pull request runs through `gh` '
                             '(default 20) and warn on what they took')
    parser.add_argument('--observed-json', metavar='FILE',
                        help='read pull request runs from FILE instead of fetching them')
    parser.add_argument('--repo', metavar='OWNER/NAME', help='for --observe; default: origin')
    parser.add_argument('--strict', action='store_true', help='exit 1 when there is a warning')
    arguments = parser.parse_args()

    root = Path(arguments.root)
    if not root.is_dir():
        print(f'verification cadence: {arguments.root} is not a directory', file=sys.stderr)
        return 2

    count, warnings, unreadable = check_declared(root, default_branch(root, arguments.default_branch))
    incomplete = bool(unreadable)
    for problem in unreadable:
        print(f'unreadable: {problem}')

    observed = None
    if arguments.observed_json or arguments.observe is not None:
        try:
            if arguments.observed_json:
                runs = json.loads(Path(arguments.observed_json).read_text(encoding='utf-8'))
            else:
                runs = fetch_runs(arguments.repo or repository_slug(root), arguments.observe)
            observed, seen = check_observed(runs)
            warnings.extend(seen)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as problem:
            print(f'unavailable: pull request runs could not be read: {problem}')
            incomplete = True

    for warning in warnings:
        print(f'warning: {warning}')
    summary = f'verification cadence: {len(warnings)} warning(s) in {count} workflow file(s)'
    if observed is not None:
        summary += f' and {observed} pull request run(s)'
    if count == 0:
        summary += '; the repository has no workflows'
    if incomplete:
        summary += '; evaluation incomplete'
    print(summary)
    if incomplete:
        return 2
    return 1 if arguments.strict and warnings else 0


if __name__ == '__main__':
    sys.exit(main())
