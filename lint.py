#!/usr/bin/env python3
"""
Knowledge Base Lint Script
执行 9 项健康检查，输出报告到 wiki/outputs/lint-YYYY-MM-DD.md
"""

import os
import re
import hashlib
import yaml
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict

# 配置
VAULT_ROOT = Path(__file__).parent.parent
WIKI_DIR = VAULT_ROOT / "wiki"
RAW_DIR = VAULT_ROOT / "raw"
OUTPUTS_DIR = WIKI_DIR / "outputs"

# 时效阈值（天）
VOLATILITY_THRESHOLDS = {
    "high": 90,
    "medium": 180,
    "low": 365
}

# 系统文件（排除检查）
SYSTEM_FILES = ["index.md", "log.md", "overview.md", "QUESTIONS.md"]


def get_today():
    return datetime.now().strftime("%Y-%m-%d")


def read_file(filepath):
    """读取文件内容"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception as e:
        return None


def parse_frontmatter(content):
    """解析 YAML frontmatter"""
    if not content:
        return None, None

    pattern = r'^---\s*\n(.*?)\n---\s*\n(.*)$'
    match = re.match(pattern, content, re.DOTALL)

    if match:
        try:
            frontmatter = yaml.safe_load(match.group(1))
            body = match.group(2)
            return frontmatter, body
        except yaml.YAMLError:
            return None, content
    return None, content


def extract_wikilinks(content):
    """提取所有 wikilinks"""
    # 匹配 [[xxx]] 格式，支持 [[xxx|alias]] 和 [[xxx#heading]]
    pattern = r'\[\[([^\]|#]+)(?:[|#][^\]]+)?\]\]'
    return re.findall(pattern, content)


def calculate_sha256(filepath):
    """计算文件 SHA-256 哈希"""
    try:
        with open(filepath, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()
    except:
        return None


def jaccard_similarity(s1, s2):
    """计算 Jaccard 相似度"""
    set1 = set(s1.lower().replace('-', ''))
    set2 = set(s2.lower().replace('-', ''))
    if not set1 or not set2:
        return 0
    intersection = len(set1 & set2)
    union = len(set1 | set2)
    return intersection / union if union > 0 else 0


def check_1_yaml_frontmatter():
    """检查 1: YAML frontmatter 合法性"""
    issues = []
    wiki_files = list(WIKI_DIR.rglob("*.md"))

    for filepath in wiki_files:
        # 跳过系统文件
        if filepath.name in SYSTEM_FILES:
            continue
        # 跳过 outputs 和 templates 目录
        if "outputs" in str(filepath) or "templates" in str(filepath):
            continue

        content = read_file(filepath)
        fm, body = parse_frontmatter(content)

        if fm is None:
            issues.append(f"❌ {filepath.relative_to(VAULT_ROOT)}: 缺少合法的 YAML frontmatter")
        elif 'type' not in fm:
            issues.append(f"⚠️ {filepath.relative_to(VAULT_ROOT)}: frontmatter 缺少 'type' 字段")
        elif 'date' not in fm:
            issues.append(f"⚠️ {filepath.relative_to(VAULT_ROOT)}: frontmatter 缺少 'date' 字段")

    return issues


def check_2_broken_wikilinks():
    """检查 2: Broken Wikilinks"""
    issues = []
    wiki_files = list(WIKI_DIR.rglob("*.md"))

    # 收集所有存在的页面（不含系统文件）
    existing_pages = set()
    for filepath in wiki_files:
        rel_path = filepath.relative_to(VAULT_ROOT)
        # 跳过系统文件
        if filepath.name in SYSTEM_FILES:
            continue
        # 跳过 outputs 目录
        if "outputs" in str(filepath):
            continue
        # 添加 slug（文件名不带扩展名）
        existing_pages.add(filepath.stem)
        # 添加相对路径（如 concepts/xxx）
        parent = filepath.parent.name
        if parent not in ["wiki", "outputs", "templates"]:
            existing_pages.add(f"{parent}/{filepath.stem}")

    # 检查所有 wikilinks
    for filepath in wiki_files:
        # 跳过系统文件
        if filepath.name in SYSTEM_FILES:
            continue
        # 跳过 outputs 目录
        if "outputs" in str(filepath):
            continue

        content = read_file(filepath)
        wikilinks = extract_wikilinks(content)

        for link in wikilinks:
            # 跳过系统文件引用
            if link in ["log", "index", "overview", "QUESTIONS"]:
                continue
            # 检查链接是否存在
            link_slug = link.split('/')[-1].split('#')[0]
            if link not in existing_pages and link_slug not in existing_pages:
                issues.append(f"❌ [[{link}]] 在 {filepath.relative_to(VAULT_ROOT)} 中引用但不存在")

    return issues


def check_3_index_consistency():
    """检查 3: Index 一致性"""
    issues = []
    index_file = WIKI_DIR / "index.md"

    if not index_file.exists():
        return ["❌ wiki/index.md 不存在"]

    # 读取 index.md 中列出的页面（简化检查）
    # 实际实现需要解析 index.md 的结构

    return issues  # 暂时返回空，实际需要解析 index.md


def check_4_stub_pages():
    """检查 4: Stub 页面（正文少于 100 字）"""
    issues = []
    wiki_files = list(WIKI_DIR.rglob("*.md"))

    for filepath in wiki_files:
        # 跳过系统文件
        if filepath.name in SYSTEM_FILES:
            continue
        # 跳过 outputs 和 templates 目录
        if "outputs" in str(filepath) or "templates" in str(filepath):
            continue

        content = read_file(filepath)
        fm, body = parse_frontmatter(content)

        if body:
            # 计算正文有效字符数（去除空白）
            effective_chars = len(re.sub(r'\s+', '', body))
            if effective_chars < 100:
                issues.append(f"⚠️ {filepath.relative_to(VAULT_ROOT)}: 正文仅 {effective_chars} 字符，可能为空壳页面")

    return issues


def check_5_duplicate_concepts():
    """检查 5: 近重复概念名称（Jaccard 相似度 > 0.7）"""
    issues = []
    concepts_dir = WIKI_DIR / "concepts"

    if not concepts_dir.exists():
        return issues

    concept_files = list(concepts_dir.glob("*.md"))
    names = [f.stem for f in concept_files]

    for i, name1 in enumerate(names):
        for name2 in names[i+1:]:
            similarity = jaccard_similarity(name1, name2)
            if similarity > 0.7:
                issues.append(f"⚠️ 近重复概念: {name1} <-> {name2} (相似度: {similarity:.2f})")

    return issues


def check_6_sha256_integrity():
    """检查 6: SHA-256 完整性"""
    issues = []
    sources_dir = WIKI_DIR / "sources"

    if not sources_dir.exists():
        return issues

    for filepath in sources_dir.glob("*.md"):
        content = read_file(filepath)
        fm, body = parse_frontmatter(content)

        if fm and 'raw_file' in fm and 'raw_sha256' in fm:
            raw_path = VAULT_ROOT / fm['raw_file']
            if raw_path.exists():
                current_hash = calculate_sha256(raw_path)
                if current_hash and current_hash != fm['raw_sha256']:
                    issues.append(f"⚠️ SOURCE MODIFIED: {filepath.stem} - 原始文件哈希已变更")

    return issues


def check_7_stale_pages():
    """检查 7: Stale 页面（超过时效阈值）"""
    issues = []
    wiki_files = list(WIKI_DIR.rglob("*.md"))
    today = datetime.now()

    for filepath in wiki_files:
        # 跳过系统文件
        if filepath.name in SYSTEM_FILES:
            continue
        # 跳过 outputs 和 templates 目录
        if "outputs" in str(filepath) or "templates" in str(filepath):
            continue

        content = read_file(filepath)
        fm, body = parse_frontmatter(content)

        if fm and 'last_reviewed' in fm:
            try:
                # 处理 last_reviewed 可能是 date 对象或字符串的情况
                if isinstance(fm['last_reviewed'], datetime.date):
                    last_reviewed = fm['last_reviewed']
                else:
                    last_reviewed = datetime.strptime(fm['last_reviewed'], '%Y-%m-%d').date()

                volatility = fm.get('domain_volatility', 'medium')
                threshold_days = VOLATILITY_THRESHOLDS.get(volatility, 180)
                age_days = (today.date() - last_reviewed).days

                if age_days > threshold_days:
                    issues.append(f"⚠️ STALE: {filepath.relative_to(VAULT_ROOT)} - 超过 {age_days} 天未审核（阈值: {threshold_days} 天）")
            except (ValueError, TypeError) as e:
                print(f"Debug: {filepath.relative_to(VAULT_ROOT)} - last_reviewed value: {fm['last_reviewed']} (type: {type(fm['last_reviewed'])})")
                pass

    return issues


def check_8_cross_language_duplicates():
    """检查 8: 跨语言重复"""
    issues = []
    concepts_dir = WIKI_DIR / "sources"

    if not concepts_dir.exists():
        return issues

    # 收集所有 source 的 URL 和 concept 的 aliases
    url_sources = {}
    empty_url_count = 0
    for filepath in concepts_dir.glob("*.md"):
        content = read_file(filepath)
        fm, body = parse_frontmatter(content)
        if fm and 'source_url' in fm:
            url = fm['source_url']
            if url is None or url.strip() == "":
                empty_url_count += 1
            else:
                if url in url_sources:
                    issues.append(f"⚠️ 重复 URL: {filepath.stem} 和 {url_sources[url]} 共享相同 source_url")
                else:
                    url_sources[url] = filepath.stem

    # 只在有2个或更多非空URL重复时才报告
    if empty_url_count >= 2 and len(url_sources) == 0:
        # 如果所有页面都没有URL，这不是问题
        pass

    # 检查 concept aliases 重叠
    concepts_dir = WIKI_DIR / "concepts"
    if concepts_dir.exists():
        aliases_map = {}
        for filepath in concepts_dir.glob("*.md"):
            content = read_file(filepath)
            fm, body = parse_frontmatter(content)
            if fm and 'aliases' in fm:
                aliases = set(fm['aliases']) if isinstance(fm['aliases'], list) else set()
                for other_slug, other_aliases in aliases_map.items():
                    overlap = aliases & other_aliases
                    if overlap:
                        issues.append(f"⚠️ Aliases 重叠: {filepath.stem} 和 {other_slug} 共享别名: {overlap}")
                aliases_map[filepath.stem] = aliases

    return issues


def check_9_wikilink_format():
    """检查 9: Wikilink 格式规范"""
    issues = []
    wiki_files = list(WIKI_DIR.rglob("*.md"))

    # 允许的格式：英文小写连字符
    valid_pattern = re.compile(r'^[a-z0-9-]+$')

    for filepath in wiki_files:
        # 跳过系统文件
        if filepath.name in SYSTEM_FILES:
            continue
        # 跳过 outputs 目录
        if "outputs" in str(filepath):
            continue

        content = read_file(filepath)
        wikilinks = extract_wikilinks(content)

        for link in wikilinks:
            # 跳过系统文件引用
            if link in ["log", "index", "overview", "QUESTIONS"]:
                issues.append(f"❌ 禁止引用系统文件: [[{link}]] 在 {filepath.relative_to(VAULT_ROOT)}")
                continue

            # 检查操作名称作为 wikilink
            if link.lower() in ["ingest", "query", "reflect", "lint", "merge"]:
                issues.append(f"❌ 禁止使用操作名称作为 wikilink: [[{link}]] 在 {filepath.relative_to(VAULT_ROOT)}")
                continue

            # 提取 slug（去掉路径前缀）
            slug = link.split('/')[-1].split('#')[0]

            # 检查非英文小写连字符格式
            if slug and not valid_pattern.match(slug):
                # 检查是否包含中文
                if re.search(r'[\u4e00-\u9fff]', slug):
                    issues.append(f"⚠️ 中文 wikilink: [[{link}]] 在 {filepath.relative_to(VAULT_ROOT)} - 应使用英文 slug 并在 aliases 字段记录中文名")
                elif re.search(r'[A-Z]', slug):
                    issues.append(f"⚠️ 驼峰 wikilink: [[{link}]] 在 {filepath.relative_to(VAULT_ROOT)} - 应使用小写连字符格式")
                elif '_' in slug:
                    issues.append(f"⚠️ 下划线 wikilink: [[{link}]] 在 {filepath.relative_to(VAULT_ROOT)} - 应使用连字符而非下划线")

    return issues


def run_all_checks():
    """执行所有检查"""
    checks = [
        ("1. YAML Frontmatter 合法性", check_1_yaml_frontmatter),
        ("2. Broken Wikilinks", check_2_broken_wikilinks),
        ("3. Index 一致性", check_3_index_consistency),
        ("4. Stub 页面", check_4_stub_pages),
        ("5. 近重复概念名称", check_5_duplicate_concepts),
        ("6. SHA-256 完整性", check_6_sha256_integrity),
        ("7. Stale 页面", check_7_stale_pages),
        ("8. 跨语言重复", check_8_cross_language_duplicates),
        ("9. Wikilink 格式规范", check_9_wikilink_format),
    ]

    results = {}
    for name, check_func in checks:
        try:
            results[name] = check_func()
        except Exception as e:
            results[name] = [f"❌ 检查执行错误: {str(e)}"]

    return results


def generate_report(results):
    """生成 lint 报告"""
    today = get_today()
    report_lines = [
        "---",
        "type: lint-report",
        "graph-excluded: true",
        f"date: {today}",
        "---",
        "",
        f"# Lint Report - {today}",
        "",
        "> 知识库健康检查报告",
        "",
        "---",
        ""
    ]

    total_issues = 0
    for check_name, issues in results.items():
        report_lines.append(f"## {check_name}")
        report_lines.append("")

        if not issues:
            report_lines.append("✅ 无问题")
        else:
            total_issues += len(issues)
            for issue in issues:
                report_lines.append(issue)

        report_lines.append("")
        report_lines.append("---")
        report_lines.append("")

    report_lines.append(f"## Summary")
    report_lines.append("")
    report_lines.append(f"- 检查项: {len(results)}")
    report_lines.append(f"- 问题总数: {total_issues}")
    report_lines.append(f"- 检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return "\n".join(report_lines)


def main():
    """主函数"""
    print("Running knowledge base lint checks...")

    # 确保输出目录存在
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    # 执行检查
    results = run_all_checks()

    # 生成报告
    report = generate_report(results)

    # 写入报告
    today = get_today()
    report_file = OUTPUTS_DIR / f"lint-{today}.md"
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report)

    print(f"Lint report written to: {report_file}")

    # 输出摘要
    total_issues = sum(len(issues) for issues in results.values())
    print(f"Total issues found: {total_issues}")

    return results


if __name__ == "__main__":
    main()