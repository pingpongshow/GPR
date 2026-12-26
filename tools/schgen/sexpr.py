"""Minimal S-expression reader/writer for KiCad files.

Quoted strings are returned as plain ``str``; bare atoms as :class:`Atom`
so they can be written back unquoted.
"""


class Atom(str):
    pass


def parse(text):
    pos = 0
    n = len(text)
    stack = [[]]
    while pos < n:
        c = text[pos]
        if c in ' \t\r\n':
            pos += 1
        elif c == '(':
            stack.append([])
            pos += 1
        elif c == ')':
            done = stack.pop()
            stack[-1].append(done)
            pos += 1
        elif c == '"':
            pos += 1
            buf = []
            while True:
                ch = text[pos]
                if ch == '\\':
                    nxt = text[pos + 1]
                    buf.append({'n': '\n', 't': '\t', '"': '"', '\\': '\\'}.get(nxt, nxt))
                    pos += 2
                elif ch == '"':
                    pos += 1
                    break
                else:
                    buf.append(ch)
                    pos += 1
            stack[-1].append(''.join(buf))
        else:
            start = pos
            while pos < n and text[pos] not in ' \t\r\n()':
                pos += 1
            stack[-1].append(Atom(text[start:pos]))
    return stack[0][0]


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'


def fmt_num(v):
    if isinstance(v, bool):
        return 'yes' if v else 'no'
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        s = ('%.4f' % v).rstrip('0').rstrip('.')
        return '0' if s in ('-0', '') else s
    return str(v)


def dump(node, indent=0):
    """Serialize nested lists in KiCad's tab-indented style."""
    if isinstance(node, list):
        if not node:
            return '()'
        head = node[0]
        simple = all(not isinstance(x, list) for x in node)
        if simple:
            return '(' + ' '.join(_atom(x) for x in node) + ')'
        parts = ['(' + _atom(head)]
        # keep leading scalars on the first line
        i = 1
        while i < len(node) and not isinstance(node[i], list):
            parts[0] += ' ' + _atom(node[i])
            i += 1
        out = parts[0]
        for child in node[i:]:
            out += '\n' + '\t' * (indent + 1) + dump(child, indent + 1)
        out += '\n' + '\t' * indent + ')'
        return out
    return _atom(node)


def _atom(x):
    if isinstance(x, Atom):
        return str(x)
    if isinstance(x, (int, float, bool)):
        return fmt_num(x)
    return q(x)


def find(node, key):
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def find_all(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]
