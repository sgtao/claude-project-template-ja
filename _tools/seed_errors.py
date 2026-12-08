#!/usr/bin/env python3
"""仕込み検査：資料や下書きの写しに、わざと誤りを入れて、審査が見つけるかを数える。

審査役（別エージェントや別の人）に写しを渡し、審査の報告に誤りがいくつ出てくるかで、
検査が本当に働いているかを確かめる。標準ライブラリのみで動く。

使い方:
  # 1. 誤りを仕込んだ写しと、答えのファイルを作る
  python3 _tools/seed_errors.py seed --in 03_outputs/report.md --out .work/seeded.md --key .work/key.json --n 5
  #    種類を選ぶ（--n は種類ごとの個数）。--docs は --kinds link,step,contradict の略
  python3 _tools/seed_errors.py seed --in docs --out .work/seeded-docs --key .work/key.json --docs --n 2
  # 2. 審査役に写しを渡し、報告を review.md に保存する（答えのファイルは渡さない）
  # 3. 採点する
  python3 _tools/seed_errors.py score --key .work/key.json --report .work/review.md

種類（--kinds。既定は number。1 行に入れる誤りは 1 つ）:
  number     数値の書き換え
  small      1〜9 の整数を ±1〜2 変える（結果は 1 以上）
  unit       数値の直後の単位を入れ替える（分と秒、%と pt、px と em、件と個、円とドル）
  negation   「できる／ある／する」で終わる文を「できない／ない／しない」にする
  link       相対リンク（今ある行き先）のファイル名を、存在しない名前にする
  step       番号付きの手順のうち、前後に続き番号がある 1 行を消す
  contradict 同じファイルに 2 回以上ある数値（0・1・2 を除く）の 1 か所だけを変える（1 つの数値につき 1 か所）
number 以外の種類は、``` で囲んだ中を対象にしない。step で消すのは 12 字以上の行。

--in にフォルダを渡すと、中の .md（再帰。.git と node_modules を除く）を対象にし、
--out のフォルダに同じ相対パスで写しを作る（.md 以外は写さない）。

答えのファイルの line は、すべての仕込み（step の行の削除を含む）を終えた後の写しの行番号
（step は、消した行の次の行）。anchor は仕込んだ値とその前後 4 字ずつ（step は消した行の先頭 12 字）。

採点: 次のどちらかが報告にあれば検出とする。
  - 行番号の指摘: 「12行目」「12 行目」「report.md:12」「L12」。フォルダのときは、同じ行にファイル名も要る
    （ファイル名:行 の形はそのままでよい）。「行 12」の形は数えない
  - 箇所の指摘: anchor のうち、仕込んだ値の全体を含み、値より 3 字以上長い部分
    （step は、消した行の先頭 12 字のうち連続 8 字以上）。数字の桁区切りと空白の数の違いは無視する
anchor のない古い答えのファイルは、行番号の指摘だけで採点する。

限界: 意味の誤り、論理の飛躍、引用の取り違えは仕込めない。手で 1〜2 個足すとよい
（足した誤りは、答えのファイルの "manual" に目印の語を書けば採点に入る）。
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path
from urllib.parse import unquote

STEP_MARK = re.compile(r"^\s*\d+[.)]\s+")
NUM_RE = re.compile(r"(?<![\w.\-])\d[\d,]*(?:\.\d+)?(?![\w\-])")
UNIT_RE = re.compile(r"(?<![\w.\-])\d[\d,]*(?:\.\d+)?[ \u00a0]?(分(?![のけ割類析])|秒|%|pt|px|em|件|個(?![人別])|円|ドル)(?![A-Za-z])")
UNIT_SWAP = {"分": "秒", "秒": "分", "%": "pt", "pt": "%", "px": "em", "em": "px", "件": "個", "個": "件",
             "円": "ドル", "ドル": "円"}
# 文の終わり（。か行末。間に [L-001] のような角かっこがあってもよい）の動詞
NEG_RE = re.compile(r"(できる|ある|する)(?=(?:\s*\[[^\]\n]*\])*(?:[。．]|\s*$))")
NEG_SWAP = {"できる": "できない", "ある": "ない", "する": "しない"}
LINK_RE = re.compile(r"\]\(([^()\s#?]+)(?:[#?][^()\s]*)?(?:\s+\"[^\"]*\")?\)")
STEP_RE = re.compile(r"^\s*(\d+)[.)]\s+\S")
# この順に仕込む。step は行を消すので最後
KINDS = ("number", "small", "unit", "negation", "link", "contradict", "step")
DOC_KINDS = ("link", "step", "contradict")


def mutate(tok, rng):
    has_comma = "," in tok
    raw = tok.replace(",", "")
    if "." in raw:
        dec = len(raw.split(".")[1])
        v = float(raw)
        new = v * rng.choice((0.7, 0.8, 1.2, 1.3)) or 1.0
        s = f"{new:.{dec}f}"
    else:
        v = int(raw)
        delta = max(1, round(v * rng.choice((0.1, 0.2, 0.3))))
        new = v + delta if (rng.random() < 0.5 or v - delta < 1) else v - delta
        s = f"{new:,}" if has_comma else str(new)
    return s


def changed_number(tok, rng):
    new = mutate(tok, rng)
    if new == tok:
        new = str(int(float(tok.replace(",", ""))) + 1)
    return new


def skip_line(line):
    return line.lstrip().startswith(("#", "```", "|--", "http"))


def body_start(line):
    return len(line) - len(re.sub(r"^\s*\d+[.)]\s+", "", line))  # 行頭の箇条番号は対象外


def numbers(line):
    """書き換えの対象になる数値"""
    if skip_line(line):
        return
    start = body_start(line)
    for m in NUM_RE.finditer(line):
        if m.start() < start or "L-" in line[max(0, m.start() - 2):m.start()]:
            continue
        if len(m.group().replace(",", "")) == 4 and m.group().startswith(("19", "20")):
            continue  # 年らしい数は対象外
        yield m


def fenced(lines):
    """``` で囲んだ部分の行番号（0 始まり）"""
    inside, found = False, set()
    for i, line in enumerate(lines):
        mark = line.lstrip().startswith("```")
        if mark or inside:
            found.add(i)
        if mark:
            inside = not inside
    return found


def link_target_missing(base, target):
    try:
        return not (base / unquote(target)).exists()
    except OSError:
        return False


def candidates(kind, docs):
    """仕込める場所。(ファイル番号, 行, 開始, 終了, 元の文字列) の一覧"""
    found = []
    for fi, d in enumerate(docs):
        lines = d["lines"]
        fence = set() if kind == "number" else fenced(lines)
        body = [(i, line) for i, line in enumerate(lines) if i not in fence]
        if kind in ("number", "small"):
            for i, line in body:
                for m in numbers(line):
                    if kind == "small" and not (m.group().isdigit() and 0 < int(m.group()) < 10):
                        continue
                    found.append((fi, i, m.start(), m.end(), m.group()))
        elif kind in ("unit", "negation"):
            pat = UNIT_RE if kind == "unit" else NEG_RE
            for i, line in body:
                if skip_line(line):
                    continue
                text = line.rstrip("\r\n")
                for m in pat.finditer(text):
                    if m.start() >= body_start(text):
                        found.append((fi, i, m.start(1), m.end(1), m.group(1)))
        elif kind == "link":
            for i, line in body:
                for m in LINK_RE.finditer(line):
                    target = m.group(1)
                    if target.startswith("/") or re.match(r"[A-Za-z][A-Za-z0-9+.\-]*:", target):
                        continue
                    if link_target_missing(d["path"].parent, target):
                        continue  # もともと切れているリンクは対象外
                    slash = target.rfind("/") + 1
                    name = target[slash:]
                    stem = name.rsplit(".", 1)[0] if name.rfind(".") > 0 else name
                    if stem in ("", ".", ".."):
                        continue
                    s = m.start(1) + slash
                    found.append((fi, i, s, s + len(stem), stem))
        elif kind == "contradict":
            seen = {}
            for i, line in body:
                for m in numbers(line):
                    value = m.group().replace(",", "")
                    if value not in ("0", "1", "2"):
                        seen.setdefault(value, []).append((fi, i, m.start(), m.end(), m.group()))
            found.extend(sorted(c for same in seen.values() if len(same) > 1 for c in same))
        elif kind == "step":
            nums = {}
            for i, line in body:
                m = STEP_RE.match(line)
                if m:
                    nums[i] = int(m.group(1))
            for i, n in nums.items():
                text = lines[i].strip()
                if nums.get(i - 1) == n - 1 and nums.get(i + 1) == n + 1 and len(text) >= 12:
                    found.append((fi, i, 0, 0, text))
    return found


def replacement(kind, cand, docs, rng):
    fi, i, s, e, old = cand
    if kind in ("number", "contradict"):
        return changed_number(old, rng)
    if kind == "small":
        v = int(old)
        return str(rng.choice([v + d for d in (-2, -1, 1, 2) if v + d >= 1]))
    if kind == "unit":
        return UNIT_SWAP[old]
    if kind == "negation":
        return NEG_SWAP[old]
    # link: 存在しない名前になるまで、後ろに足す
    line = docs[fi]["lines"][i]
    whole = LINK_RE.search(line, line.rfind("](", 0, s))
    head, tail = line[whole.start(1):s], line[e:whole.end(1)]
    new = old + rng.choice(("_old", "_v2", "-new", "s"))
    while not link_target_missing(docs[fi]["path"].parent, head + new + tail):
        new += "_x"
    return new


def pick(cands, n, rng, used):
    picked = []
    for c in rng.sample(cands, len(cands)):
        spot = (c[0], c[1])
        if spot not in used:
            picked.append(c)
            used.add(spot)
        if len(picked) == n:
            break
    return picked


def pick_steps(cands, n, rng, used):
    """消す行と、その次の行（答えの行番号が指す行）の両方が、ほかの仕込みに使われていないものを選ぶ"""
    picked = []
    for c in rng.sample(cands, len(cands)):
        spots = {(c[0], c[1]), (c[0], c[1] + 1)}
        if len(picked) < n and not spots & used:
            picked.append(c)
            used.update(spots)
    return picked


def pick_contradictions(cands, n, rng, used):
    """同じ数値につき 1 か所だけを選び、食い違いの相手になる行は、ほかの仕込み（行の削除を含む）に使わせない"""
    picked, done = [], set()
    for c in rng.sample(cands, len(cands)):
        spot, group = (c[0], c[1]), (c[0], c[4].replace(",", ""))
        if len(picked) >= n or group in done or spot in used:
            continue
        partners = [(o[0], o[1]) for o in cands if o != c and (o[0], o[4].replace(",", "")) == group
                    and ((o[0], o[1]) == spot or (o[0], o[1]) not in used)]
        if partners:
            picked.append(c)
            done.add(group)
            used.update((spot, partners[0]))
    return picked


def load_docs(inp, out):
    src = Path(inp)
    if not src.is_dir():
        paths, folder = [(src.name, src)], False
    else:
        folder, skip = True, Path(out).resolve()
        if skip == src.resolve():
            sys.exit("--out には、--in と別のフォルダを指定してください。")
        paths = []
        for p in sorted(src.rglob("*.md")):
            rel = p.relative_to(src)
            if p.is_file() and not {".git", "node_modules"} & set(rel.parts) and skip not in p.resolve().parents:
                paths.append((rel.as_posix(), p))
        if not paths:
            sys.exit(f".md がありません: {inp}")
    docs = [{"file": name, "path": p, "lines": p.read_text(encoding="utf-8").splitlines(keepends=True)}
            for name, p in paths]
    return docs, folder


def parse_kinds(a):
    asked = [k.strip() for k in (a.kinds or "").split(",") if k.strip()]
    unknown = [k for k in asked if k not in KINDS]
    if unknown:
        sys.exit(f"知らない種類: {', '.join(unknown)}（{', '.join(KINDS)}）")
    if a.docs:
        asked += DOC_KINDS
    return [k for k in KINDS if k in asked] or ["number"]


def cmd_seed(a):
    kinds = parse_kinds(a)
    docs, folder = load_docs(a.inp, a.out)
    used, seeds, short = set(), [], []
    for kind in kinds:
        # number の乱数は --seed そのまま（種類を足す前と同じ写しになる）。ほかは種類ごとに別の乱数
        rng = random.Random(a.seed if kind == "number" else f"{a.seed}:{kind}")
        cands = candidates(kind, docs)
        if not cands and kinds == ["number"]:
            sys.exit("書き換えられる数値がありません。")
        picker = {"contradict": pick_contradictions, "step": pick_steps}.get(kind, pick)
        picked = sorted(picker(cands, a.n, rng, used))
        for c in picked:
            new = "" if kind == "step" else replacement(kind, c, docs, rng)
            seeds.append((kind, c, new))
        if len(picked) < a.n:
            short.append((kind, len(picked)))
    if not seeds:
        sys.exit("仕込めるものがありません。")

    removed = {(c[0], c[1]) for kind, c, _ in seeds if kind == "step"}
    for kind, (fi, i, s, e, _), new in seeds:  # 1 行に 1 つなので、位置はずれない
        if kind != "step":
            line = docs[fi]["lines"][i]
            docs[fi]["lines"][i] = line[:s] + new + line[e:]

    def final_line(fi, i):
        """行の削除を終えた後の行番号（1 始まり）"""
        return i + 1 - sum(1 for f, d in removed if f == fi and d < i)

    key = []
    for kind, (fi, i, s, _, old), new in seeds:
        lines = docs[fi]["lines"]
        if kind == "step":
            at_line, anchor, at, shown = i + 1, old[:12], 0, lines[i + 1]
        else:
            text = lines[i].rstrip("\r\n")
            pre, post = text[max(0, s - 4):s], text[s + len(new):s + len(new) + 4]
            at_line, anchor, at, shown = i, pre + new + post, len(pre), lines[i]
        key.append((fi, final_line(fi, at_line), {
            "kind": kind, "anchor": anchor, "anchor_at": at, "original": old, "seeded": new,
            "context": shown.strip()[:80]}))
    key = [{"id": n, "file": docs[fi]["file"], "line": line, **item}
           for n, (fi, line, item) in enumerate(sorted(key, key=lambda k: k[:2]), 1)]
    rest = "\n".join(x for fi, d in enumerate(docs) for i, x in enumerate(d["lines"]) if (fi, i) not in removed)
    for item in key:  # 消した行は、ほかの行にない 8 字の並びだけを引用の手がかりにする
        if item["kind"] == "step":
            body = STEP_MARK.sub("", item["original"])
            item["grams"] = [body[i:i + 8] for i in range(len(body) - 7) if body[i:i + 8] not in rest]

    for fi, d in enumerate(docs):
        dest = Path(a.out) / d["file"] if folder else Path(a.out)
        if folder:
            dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("".join(x for i, x in enumerate(d["lines"]) if (fi, i) not in removed), encoding="utf-8")
    total_lines = sum(1 for fi, d in enumerate(docs) for i in range(len(d["lines"])) if (fi, i) not in removed)
    answer = {"seeded": key, "manual": [], "mode": "dir" if folder else "file", "lines": total_lines}
    if folder:
        answer["files"] = [d["file"] for d in docs]
    else:
        answer["out"] = Path(a.out).name
    Path(a.key).write_text(json.dumps(answer, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"誤りを {len(key)} 個入れました: {a.out}（答え: {a.key}）")
    for kind, got in short:
        if kinds == ["number"]:
            print(f"  注意: 数値が少なく、{a.n} 個は入れられませんでした。")
        else:
            print(f"  注意: {kind} は候補が少なく、{a.n} 個のうち {got} 個だけ入れました。")


def cited_names(item, key):
    """報告でそのファイルを指すのに使える名前と、行番号の指摘にファイル名が要るかどうか"""
    path = item.get("file")
    if key.get("mode") == "dir" and path:
        files = set(key.get("files") or [k.get("file") for k in key.get("seeded", [])])
        base = path.rsplit("/", 1)[-1]
        names = [path]
        if sum(1 for f in files if f and f.rsplit("/", 1)[-1] == base) == 1:
            names.append(base)  # 同じ名前のファイルがほかになければ、名前だけでもよい
        return names, True
    return [n for n in (path, key.get("out")) if n], False


def line_cited(item, key, report):
    n = int(item["line"])
    names, need_file = cited_names(item, key)
    number = re.compile(rf"(?<!\d){n}[ \u3000]?行目|(?<![A-Za-z0-9])L{n}(?!\d)")
    for line in report.splitlines():
        if any(re.search(rf"(?<![\w.\-]){re.escape(name)}:{n}(?!\d)", line) for name in names):
            return True
        if number.search(line) and (not need_file or any(
                re.search(rf"(?<![\w.\-]){re.escape(name)}(?![A-Za-z0-9_])", line) for name in names)):
            return True
    return False


def plain(text):
    """桁区切りのカンマをなくし、続く空白を 1 つにする"""
    return re.sub(r"\s+", " ", re.sub(r"(?<=\d),(?=\d)", "", text))


def anchor_cited(item, report):
    anchor = item.get("anchor")
    if not anchor:
        return False
    if item.get("kind") == "step":
        return any(g in report for g in item.get("grams", []))  # grams のない古い答えは、行番号だけで採点する
    value = item.get("seeded", "")
    at = item.get("anchor_at", anchor.find(value))
    if not value or at < 0 or anchor[at:at + len(value)] != value:
        return False
    pre, post, flat = anchor[:at], anchor[at + len(value):], plain(report)
    return any(plain(pre[len(pre) - a:] + value + post[:b]) in flat
               for a in range(len(pre) + 1) for b in range(len(post) + 1) if a + b >= 3)


def cited_line_count(report):
    """報告の中の、行番号の指摘の種類の数。"""
    return len({m for rx in (r"(?<!\d)(\d+)\s*行目", r"(?<![A-Za-z0-9])L(\d+)(?!\d)", r"\.md:(\d+)")
                for m in re.findall(rx, report)})


def cmd_score(a):
    key = json.loads(Path(a.key).read_text(encoding="utf-8"))
    report = Path(a.report).read_text(encoding="utf-8")
    num = len(key.get("seeded", []))
    cited, limit = cited_line_count(report), max(40, 8 * num)
    if key.get("lines"):  # 短い文書では、行数の半分を超える指摘も判定しない
        limit = min(limit, max(num + 5, key["lines"] // 2))
    if cited > limit:
        print(f"判定できません：行番号の指摘が {cited} 件あり、仕込み {num} 件に対して多すぎる（上限 {limit}）。"
              "当てずっぽうと区別できないので、指摘ごとに理由を書かせて審査をやり直してください")
        sys.exit(1)
    found, total, by_kind = 0, 0, {}
    for k in key.get("seeded", []):
        total += 1
        kind = k.get("kind", "number")
        hit = line_cited(k, key, report) or anchor_cited(k, report)
        found += hit
        count = by_kind.setdefault(kind, [0, 0])
        count[0] += hit
        count[1] += 1
        where = f"{k['file']} の " if key.get("mode") == "dir" else ""
        change = f"{k['original']} → {k['seeded']}" if kind != "step" else f"行を削除: {k['original'][:40]}"
        print(f"  {'検出' if hit else '見逃し'}  {where}{k['line']}行目  [{kind}] {change}")
    for word in key.get("manual", []):
        total += 1
        hit = word in report
        found += hit
        print(f"  {'検出' if hit else '見逃し'}  手で入れた誤り（目印: {word}）")
    if by_kind:
        print("種類ごと:")
        for kind, (got, num) in by_kind.items():
            print(f"  {kind}: {got}/{num}（{got / num:.0%}）")
        hard = [kind for kind, (got, num) in by_kind.items() if got / num < 0.5]
        if hard:
            print(f"審査では見つかりにくい種類: {', '.join(hard)}")
    rate = found / total if total else 0
    print(f"結果: {found}/{total} 個を検出（{rate:.0%}）")
    print("目安: 8 割未満なら、審査の指示か、渡す資料を見直す。")
    sys.exit(0 if rate >= a.threshold else 1)


def main():
    ap = argparse.ArgumentParser(description="仕込み検査")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed")
    s.add_argument("--in", dest="inp", required=True, help=".md などのファイル、またはフォルダ")
    s.add_argument("--out", required=True); s.add_argument("--key", required=True)
    s.add_argument("--kinds", help=f"仕込む種類（カンマ区切り。既定 number）: {','.join(KINDS)}")
    s.add_argument("--docs", action="store_true", help=f"--kinds {','.join(DOC_KINDS)} の略")
    s.add_argument("--n", type=int, default=5, help="種類ごとの個数")
    s.add_argument("--seed", type=int, default=42); s.set_defaults(f=cmd_seed)
    s = sub.add_parser("score")
    s.add_argument("--key", required=True); s.add_argument("--report", required=True)
    s.add_argument("--threshold", type=float, default=0.8); s.set_defaults(f=cmd_score)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
