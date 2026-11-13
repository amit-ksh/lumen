"""Collect compile/link input evidence inside the qualified Zeek source image."""

import hashlib
import json
import posixpath
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

SOURCE_LOCK = Path("/reviewed/source-lock.json")


def parse_package_owners(output: str, paths: set[str]) -> dict[str, str]:
    owners: dict[str, str] = {}
    for line in output.splitlines():
        package, separator, path = line.rpartition(": ")
        if (
            not separator
            or not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?", package)
            or path not in paths
            or path in owners
        ):
            raise ValueError("Ambiguous, malformed or unexpected package ownership")
        owners[path] = package
    if owners.keys() != paths:
        raise ValueError("Missing system-header package ownership")
    return owners


def attribute_headers(
    files: dict[str, dict[str, Any]], source_owners: dict[str, str]
) -> dict[str, Any]:
    system = {name for name, row in files.items() if row["kind"] == "system_header"}
    result = subprocess.run(
        ["dpkg-query", "-S", *sorted(system)], capture_output=True, text=True, check=True
    )
    if result.stderr:
        raise ValueError("Unexpected package ownership diagnostics")
    owners = parse_package_owners(result.stdout, system)
    packages = sorted(set(owners.values()))
    result = subprocess.run(
        [
            "dpkg-query",
            "-W",
            "-f=${binary:Package}\t${Version}\t${source:Package}\t${source:Version}\n",
            *packages,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    metadata = {}
    for line in result.stdout.splitlines():
        package, version, source, source_version = line.split("\t")
        assert package in packages and package not in metadata
        assert version and source and source_version
        metadata[package] = {
            "version": version,
            "source_package": source,
            "source_version": source_version,
        }
    assert not result.stderr and sorted(metadata) == packages
    source_hashes: dict[str, list[dict[str, str]]] = {}
    for name, component in sorted(source_owners.items()):
        path = Path(name)
        assert path.is_file() and path.stat().st_size <= 16 * 1024 * 1024
        with path.open("rb") as stream:
            digest = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
        source_hashes.setdefault(digest, []).append({"path": name, "component": component})
    installed = {}
    for name, row in files.items():
        if row["kind"] != "installed_project_header":
            continue
        sources = source_hashes.get(row["sha256"], [])
        generated = sorted(
            path
            for path, candidate in files.items()
            if candidate["kind"] == "generated" and candidate["sha256"] == row["sha256"]
        )
        assert sources or generated, ("unmatched_installed_header", name)
        installed[name] = {
            "sha256": row["sha256"],
            "matching_locked_source_paths": sources,
            "matching_generated_inputs": generated,
        }
    return {
        "scope": (
            "Observed compiler-header provenance; distribution ownership does not establish "
            "runtime embedding, pristine package bytes or vulnerability applicability. "
            "Byte matches preserve all candidate sources and do not prove unique origin."
        ),
        "system_header_owners": owners,
        "system_header_packages": metadata,
        "installed_header_matches": installed,
    }


def project_for_path(path: str, projects: dict[str, dict[str, Any]]) -> str:
    matches = [root for root in projects if path == root or path.startswith(root + "/")]
    if not matches:
        raise ValueError("Generated compiler input has no observed build project: " + path)
    return max(matches, key=len)


def attribute_generated(
    files: dict[str, dict[str, Any]], source_owners: dict[str, str]
) -> dict[str, Any]:
    projects: dict[str, dict[str, Any]] = {}
    for cache in sorted(Path("/build").rglob("CMakeCache.txt")):
        pairs: dict[str, dict[str, str]] = {}
        for name, role, value in re.findall(
            r"^([^#\n:=]+)_(SOURCE|BINARY)_DIR:[^=\n]+=([^\n]+)$",
            cache.read_text(encoding="utf-8"),
            re.MULTILINE,
        ):
            pairs.setdefault(name, {})[role] = value
        for name, pair in pairs.items():
            if pair.keys() != {"SOURCE", "BINARY"}:
                continue
            source = Path(pair["SOURCE"]).resolve()
            owner = source_owners.get(str(source / "CMakeLists.txt"))
            if owner is None:
                continue
            binary = posixpath.normpath(pair["BINARY"])
            assert binary.startswith("/build/")
            row = {
                "project": name,
                "component": owner,
                "source_directory": str(source),
                "definition": str(source / "CMakeLists.txt"),
                "observed_build_metadata": str(cache),
                "build_metadata_sha256": "sha256:" + hashlib.sha256(cache.read_bytes()).hexdigest(),
            }
            assert binary not in projects, ("ambiguous_build_project", binary)
            projects[binary] = row
    makefile = Path("/build/util-linux/Makefile")
    sources = re.findall(r"^top_srcdir = (.+)$", makefile.read_text(), re.MULTILINE)
    assert len(sources) == 1
    definition = Path(sources[0]).resolve() / "configure.ac"
    projects[str(makefile.parent)] = {
        "project": "util-linux",
        "component": source_owners[str(definition)],
        "source_directory": str(definition.parent),
        "definition": str(definition),
        "observed_build_metadata": str(makefile),
        "build_metadata_sha256": "sha256:" + hashlib.sha256(makefile.read_bytes()).hexdigest(),
    }
    assignments = {}
    for path, row in files.items():
        if row["kind"] == "generated":
            binary = project_for_path(path, projects)
            assignments[path] = {
                "binary_directory": binary,
                "component": projects[binary]["component"],
            }
    return {
        "scope": (
            "Closest observed configured build-project ownership, not exact generator-input "
            "lineage, code retention, runtime behavior or vulnerability applicability"
        ),
        "projects": projects,
        "generated_input_projects": assignments,
    }


def version_declaration(path: Path, pattern: str) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    matches = list(re.finditer(pattern, text, re.MULTILINE))
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous version declaration: " + str(path))
    match = matches[0]
    return {
        "declared_version": ".".join(match.groups()),
        "path": str(path),
        "sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
        "line": text[: match.start()].count("\n") + 1,
        "declaration": match.group(0),
    }


def component_catalog(lock: dict[str, Any], files: dict[str, dict[str, Any]]) -> dict[str, Any]:
    specifications = {
        "zeek": ("VERSION", r"\A([^\n]+)\n?\Z"),
        "zeek-module-01": ("VERSION", r"\A([^\n]+)\n?\Z"),
        "zeek-module-03": ("CMakeLists.txt", r"set\(PROJECT_VERSION ([0-9.]+)\)"),
        "zeek-module-05": ("CMakeLists.txt", r"project\(ztd.out_ptr VERSION ([0-9.]+)"),
        "zeek-module-06": ("CMakeLists.txt", r"project\(prometheus-cpp\s+VERSION ([0-9.]+)"),
        "zeek-module-07": (
            "CMakeLists.txt",
            r"project\(ixwebsocket LANGUAGES C CXX VERSION ([0-9.]+)\)",
        ),
        "zeek-module-08": (
            "CMakeLists.txt",
            r"project\(\s*expected_lite\s+VERSION ([0-9.]+)",
        ),
        "zeek-module-10": ("VERSION", r"\A([^\n]+)\n?\Z"),
        "zeek-module-12": ("CMakeLists.txt", r'set\(CIVETWEB_VERSION "([0-9.]+)"'),
        "zeek-module-13": ("VERSION", r"\A([^\n]+)\n?\Z"),
        "pcap": ("VERSION", r"\A([^\n]+)\n?\Z"),
        "cares": ("CMakeLists.txt", r'PROJECT \(c-ares LANGUAGES C VERSION "([0-9.]+)"'),
        "sqlite": ("sqlite3.h", r'^#define SQLITE_VERSION\s+"([0-9.]+)"'),
        "util-upstream": (".tarball-version", r"\A([^\n]+)\n?\Z"),
        "util-debian": ("debian/changelog", r"\Autil-linux \(([^)]+)\)"),
    }
    catalog = {}
    for component, entry in lock["components"].items():
        root = Path("/src") / entry["root"]
        evidence = None
        if component in specifications:
            relative, pattern = specifications[component]
            evidence = version_declaration(root / relative, pattern)
        elif component == "zeek-module-02":
            evidence = version_declaration(
                root / "include/rapidjson/rapidjson.h",
                r"^#define RAPIDJSON_MAJOR_VERSION ([0-9]+)\n"
                r"#define RAPIDJSON_MINOR_VERSION ([0-9]+)\n"
                r"#define RAPIDJSON_PATCH_VERSION ([0-9]+)",
            )
        elif component == "zeek-module-14":
            evidence = version_declaration(
                root / "libcaf_core/caf/config.hpp", r"^#define CAF_VERSION ([0-9]+)$"
            )
            number = int(evidence["declared_version"])
            evidence["declared_version"] = f"{number // 10000}.{number // 100 % 100}.{number % 100}"
            evidence["encoding"] = "CAF_VERSION major*10000 + minor*100 + patch"
        catalog[component] = {
            "source_identity": entry,
            "version_evidence": evidence,
            "observed_source_input_count": sum(
                row.get("component") == component for row in files.values()
            ),
        }
    vendored_groups = {
        "convertutf": ["ConvertUTF.c", "ConvertUTF.h"],
        "bsd-getopt-long": ["bsd-getopt-long.c", "bsd-getopt-long.h"],
        "tcpdump-derived-in-cksum": ["in_cksum.cc"],
        "modp-numtoa": ["modp_numtoa.c", "modp_numtoa.h"],
        "patricia": ["patricia.c", "patricia.h"],
        "setsignal": ["setsignal.c", "setsignal.h"],
        "bsd-strsep": ["strsep.c"],
        "freebsd-derived-inet-ntop": ["zeek_inet_ntop.c", "zeek_inet_ntop.h"],
        "doctest": ["doctest.h"],
        "jthread": ["jthread.hpp", "stop_token.hpp"],
    }
    consumed = {
        row["resolved_path"]: row["sha256"]
        for row in files.values()
        if row.get("component") == "zeek"
    }
    vendored = {}
    assigned: set[str] = set()
    for name, names in vendored_groups.items():
        paths = {
            path: digest
            for path, digest in consumed.items()
            if path.startswith("/src/zeek/src/3rdparty/") and Path(path).name in names
        }
        assert paths, ("missing_reviewed_vendored_inputs", name)
        assigned.update(paths)
        evidence = None
        if name == "doctest":
            evidence = version_declaration(
                Path("/src/zeek/src/3rdparty/doctest.h"),
                r"^#define DOCTEST_VERSION_MAJOR ([0-9]+)\n"
                r"#define DOCTEST_VERSION_MINOR ([0-9]+)\n"
                r"#define DOCTEST_VERSION_PATCH ([0-9]+)",
            )
        vendored[name] = {
            "parent_component": "zeek",
            "parent_source_revision": lock["components"]["zeek"]["commit"],
            "consumed_file_sha256": paths,
            "version_evidence": evidence,
        }
    unassigned = sorted(
        path
        for path in consumed
        if path.startswith("/src/zeek/src/3rdparty/") and path not in assigned
    )
    assert not unassigned, ("unassigned_zeek_flat_vendored_input", unassigned)
    vendored["binpac-runtime"] = {
        "parent_component": "zeek",
        "parent_source_revision": lock["components"]["zeek"]["commit"],
        "consumed_file_sha256": {
            path: digest
            for path, digest in consumed.items()
            if path.startswith("/src/zeek/tools/binpac/")
        },
        "version_evidence": None,
    }
    assert vendored["binpac-runtime"]["consumed_file_sha256"]
    return {
        "scope": (
            "Locked source identities, observed upstream version literals and reviewed vendored "
            "input groups. Declared versions are not unmodified-release or applicability claims; "
            "missing release versions remain null with exact parent revision/file hashes."
        ),
        "locked_source_components": catalog,
        "local_build_and_patch_inputs": lock["local_files"],
        "zeek_vendored_input_groups": vendored,
        "all_transitive_embedded_components_reviewed": False,
    }


def collect() -> dict[str, Any]:
    if not __debug__:
        raise RuntimeError("Compile input evidence requires assertions enabled")
    if not SOURCE_LOCK.is_file():
        raise RuntimeError("Run this collector inside the qualified Zeek source image")
    specifications = {
        "/build/zeek": ["src/zeek", "tools/zeek-cut/zeek-cut", "tools/binpac/lib/libbinpac.so"],
        "/build/broker": ["broker/libbroker/libbroker.so.2.8"],
        "/build/pcap": ["libpcap.so.1.10.7"],
        "/build/cares": ["lib/libcares.so.2.19.8"],
        "/build/zeek/libkqueue-build": ["libkqueue.a"],
    }
    roots = [
        posixpath.join(base, target)
        for base, targets in specifications.items()
        for target in targets
    ]
    lock = json.loads(SOURCE_LOCK.read_text(encoding="utf-8"))
    source_owners = {"/src/" + entry["path"]: entry["component"] for entry in lock["files"]}
    producers: dict[str, dict[str, Any]] = {}
    metadata: dict[str, dict[str, Any]] = {}
    for build_file in sorted(
        Path("/build").rglob("build.ninja"), key=lambda value: (len(value.parts), str(value))
    ):
        base = str(build_file.parent)
        targets = specifications.get(base, [])
        result = subprocess.run(
            ["ninja", "-C", base, "-t", "compdb", "-x"], capture_output=True, text=True
        )
        if result.returncode:
            raise RuntimeError(result.stderr)
        assert len(result.stdout) <= 16 * 1024 * 1024
        rows = json.loads(result.stdout)
        database = Path(base) / "compile_commands.json"
        metadata[base] = {
            "target_rows": len(rows),
            "targets": targets,
            "compilation_database_present": database.exists(),
        }
        for row in rows:
            output = posixpath.normpath(posixpath.join(base, row["output"]))
            if output in producers:
                previous = producers[output]
                assert base.startswith(previous["base"] + "/") or previous["row"] == row
            producers[output] = {"base": base, "row": row}

    aliases = {
        "/opt/broker/lib/libbroker.so.2.8": "/build/broker/broker/libbroker/libbroker.so.2.8",
        "/opt/pcap/lib/libpcap.so.1.10.7": "/build/pcap/libpcap.so.1.10.7",
        "/opt/cares/lib/libcares.so.2.19.8": "/build/cares/lib/libcares.so.2.19.8",
    }
    visited: set[str] = set()
    units: dict[str, dict[str, Any]] = {}
    external_libraries: set[str] = set()
    linker_flags: set[str] = set()
    link_commands: dict[str, dict[str, Any]] = {}
    copied_archives: dict[str, dict[str, Any]] = {}
    pending = list(roots)
    while pending:
        path = pending.pop()
        if Path(path).is_symlink():
            path = str(Path(path).resolve())
        path = aliases.get(path, path)
        if path in visited:
            continue
        visited.add(path)
        if path not in producers:
            if path.startswith("/build/") and path.endswith(".a") and Path(path).is_file():
                archive_hash = hashlib.sha256(Path(path).read_bytes()).hexdigest()
                matches = sorted(
                    candidate
                    for candidate in producers
                    if candidate != path
                    and candidate.endswith(".a")
                    and Path(candidate).is_file()
                    and hashlib.sha256(Path(candidate).read_bytes()).hexdigest() == archive_hash
                )
                assert matches, ("missing_identical_archive_producer", path)
                copied_archives[path] = {
                    "sha256": "sha256:" + archive_hash,
                    "identical_built_producers": matches,
                }
                pending.extend(matches)
                continue
            assert path.startswith(("/usr/", "/lib/")), ("unattributed_library_producer", path)
            external_libraries.add(path)
            continue
        producer = producers[path]
        base, row = producer["base"], producer["row"]
        arguments = shlex.split(row["command"])
        assert not any(argument.startswith("@") for argument in arguments), (
            "unexpanded_response",
            path,
        )
        if "-c" in arguments:
            source = posixpath.normpath(posixpath.join(base, row["file"]))
            assert Path(source).is_file() and Path(path).is_file()
            units[path] = {
                "base": base,
                "output": row["output"],
                "source": source,
                "compile_command_sha256": "sha256:"
                + hashlib.sha256(row["command"].encode()).hexdigest(),
            }
            continue
        inputs: set[str] = set()
        for argument in arguments:
            if argument.startswith("-l"):
                linker_flags.add(argument)
            if not argument.startswith("-") and re.search(r"\.(?:o|a|so(?:\.[0-9.]+)?)$", argument):
                value = posixpath.normpath(posixpath.join(base, argument))
                if value != path:
                    inputs.add(value)
        assert inputs, ("empty_link_inputs", path, row["command"])
        link_commands[path] = {
            "command_sha256": "sha256:" + hashlib.sha256(row["command"].encode()).hexdigest(),
            "inputs": sorted(inputs),
        }
        pending.extend(inputs)

    assert "/src/zeek/tools/binpac/src/pac_cstr.cc" not in {row["source"] for row in units.values()}
    assert any(
        row["source"] == "/src/zeek/src/3rdparty/sqlite3.c" and row["base"] == "/build/zeek"
        for row in units.values()
    )
    assert any(
        row["source"] == "/src/zeek/src/3rdparty/sqlite3.c" and row["base"] == "/build/broker"
        for row in units.values()
    )
    assert any(row["source"].startswith("/src/zeek/auxil/libkqueue/") for row in units.values())

    all_files: set[str] = set()
    for base in specifications:
        expected = {path for path, row in units.items() if row["base"] == base}
        if not expected:
            continue
        command = [
            "ninja",
            "-C",
            base,
            "-t",
            "deps",
            *(units[path]["output"] for path in sorted(expected)),
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr)
        assert len(result.stdout) <= 64 * 1024 * 1024
        observed: dict[str, dict[str, Any]] = {}
        current = None
        for line in result.stdout.splitlines():
            if not line:
                continue
            if not line.startswith(" "):
                target, details = line.split(": #deps ", 1)
                current = posixpath.normpath(posixpath.join(base, target))
                assert current in expected and "(VALID)" in details
                count = int(details.split(",", 1)[0])
                observed[current] = {"expected_count": count, "paths": []}
            else:
                assert current is not None and line.startswith("    ")
                value = posixpath.normpath(posixpath.join(base, line[4:]))
                observed[current]["paths"].append(value)
        assert set(observed) == expected
        for output, item in observed.items():
            assert len(item["paths"]) == item["expected_count"]
            all_files.update(item["paths"])
            units[output]["dependency_count"] = len(item["paths"])
            units[output]["dependency_paths_sha256"] = (
                "sha256:"
                + hashlib.sha256(("\n".join(sorted(item["paths"])) + "\n").encode()).hexdigest()
            )

    make_base = Path("/build/util-linux")
    query = subprocess.run(
        ["make", "--question", "--print-data-base", "--no-print-directory", "nsenter", "unshare"],
        cwd=make_base,
        capture_output=True,
        text=True,
    )
    assert query.returncode == 0, (query.returncode, query.stderr)
    make_rules: dict[str, list[str]] = {}
    for target in ("nsenter", "unshare"):
        lines = [line for line in query.stdout.splitlines() if line.startswith(target + ": ")]
        assert len(lines) == 1
        make_rules[target] = shlex.split(lines[0].split(": ", 1)[1])
        assert "libcommon.la" in make_rules[target]

    archive = make_base / ".libs/libcommon.a"
    members = subprocess.check_output(["ar", "t", str(archive)], text=True).splitlines()
    assert len(members) == len(set(members)) == 34
    make_objects: list[tuple[Path, Path, dict[str, Any] | None]] = []
    for prerequisite in sorted(
        {value for values in make_rules.values() for value in values if value.endswith(".o")}
    ):
        obj = make_base / prerequisite
        dep = obj.parent / ".deps" / (obj.stem + ".Po")
        assert obj.is_file() and dep.is_file()
        make_objects.append((obj, dep, None))
    assert len(make_objects) == 6
    for member in members:
        assert Path(member).name == member and member.endswith(".o")
        content = subprocess.check_output(["ar", "p", str(archive), member])
        digest = hashlib.sha256(content).hexdigest()
        candidates = [make_base / "lib" / member, make_base / "lib/.libs" / member]
        object_matches = [
            path
            for path in candidates
            if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest
        ]
        assert object_matches, ("archive_member_object_mismatch", member)
        dep = make_base / "lib/.deps" / (Path(member).stem + ".Plo")
        assert dep.is_file()
        make_objects.append(
            (
                object_matches[0],
                dep,
                {
                    "archive": str(archive),
                    "member": member,
                    "sha256": "sha256:" + digest,
                    "matching_object_paths": [str(path) for path in object_matches],
                },
            )
        )
    for obj, dep, membership in make_objects:
        first = dep.read_text().replace(chr(92) + chr(10), " ").splitlines()[0]
        target, raw_inputs = first.split(":", 1)
        assert len(shlex.split(target)) == 1
        dependencies = [
            posixpath.normpath(posixpath.join(str(make_base), name))
            for name in shlex.split(raw_inputs)
        ]
        assert (
            dependencies
            and dependencies[0].startswith("/src/util-linux/")
            and dependencies[0].endswith(".c")
        )
        all_files.update(dependencies)
        row = {
            "base": str(make_base),
            "output": str(obj.relative_to(make_base)),
            "source": dependencies[0],
            "producer_kind": "observed_make_target_and_compiler_dependency_file",
            "dependency_file": str(dep),
            "dependency_file_sha256": "sha256:" + hashlib.sha256(dep.read_bytes()).hexdigest(),
            "dependency_count": len(dependencies),
            "dependency_paths_sha256": "sha256:"
            + hashlib.sha256((chr(10).join(sorted(dependencies)) + chr(10)).encode()).hexdigest(),
        }
        if membership:
            row["archive_membership"] = membership
        assert str(obj) not in units
        units[str(obj)] = row
    make_evidence = {
        "query_exit": query.returncode,
        "target_prerequisites": make_rules,
        "makefile_sha256": "sha256:"
        + hashlib.sha256((make_base / "Makefile").read_bytes()).hexdigest(),
        "common_archive_sha256": "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest(),
        "direct_objects": 6,
        "byte_verified_archive_members": len(members),
    }

    files: dict[str, dict[str, Any]] = {}
    for name in sorted(all_files):
        assert name.startswith(("/src/", "/build/", "/opt/", "/usr/", "/lib/"))
        input_file = Path(name)
        assert input_file.is_file(), ("missing_compiler_input", name)
        assert str(input_file.resolve()).startswith(("/src/", "/build/", "/opt/", "/usr/", "/lib/"))
        assert input_file.stat().st_size <= 16 * 1024 * 1024
        with input_file.open("rb") as stream:
            digest = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
        resolved = str(input_file.resolve())
        owner = source_owners.get(name, source_owners.get(resolved))
        kind = (
            "locked_source"
            if owner
            else "generated"
            if name.startswith("/build/")
            else "installed_project_header"
            if name.startswith("/opt/")
            else "system_header"
            if name.startswith(("/usr/", "/lib/"))
            else "unmapped_source"
        )
        files[name] = {
            "sha256": digest,
            "bytes": input_file.stat().st_size,
            "kind": kind,
            "resolved_path": resolved,
        }
        if owner:
            files[name]["component"] = owner
    assert "/src/zeek/auxil/rapidjson/include/rapidjson/document.h" in files
    assert (
        files["/src/zeek/auxil/rapidjson/include/rapidjson/document.h"]["component"]
        == "zeek-module-02"
    )
    summary = {
        "runtime_compilation_units": len(units),
        "unique_compiler_inputs": len(files),
        "observed_source_component_ids": sorted(
            {row["component"] for row in files.values() if "component" in row}
        ),
        "unmapped_source_paths": sorted(
            name for name, row in files.items() if row["kind"] == "unmapped_source"
        ),
        "util_linux_make_coverage_complete": True,
        "embedded_component_attribution_complete": False,
        "scope": (
            "Actual runtime-target compilation/link input coverage; static-archive members are "
            "conservative and code retention/reachability is not inferred"
        ),
    }
    return {
        "schema_version": 1,
        "source_lock_sha256": "sha256:" + hashlib.sha256(SOURCE_LOCK.read_bytes()).hexdigest(),
        "summary": summary,
        "builds": metadata,
        "make_evidence": make_evidence,
        "units": units,
        "files": files,
        "header_attribution": attribute_headers(files, source_owners),
        "build_project_attribution": attribute_generated(files, source_owners),
        "component_catalog": component_catalog(lock, files),
        "links": link_commands,
        "copied_archive_aliases": copied_archives,
        "system_linked_libraries": sorted(external_libraries),
        "system_linker_flags": sorted(linker_flags),
    }


if __name__ == "__main__":
    print(json.dumps(collect(), sort_keys=True))
