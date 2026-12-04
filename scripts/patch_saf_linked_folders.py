#!/usr/bin/env python3
"""Patch Sugoi's folder importer to use direct local filesystem access only.

Folder import must not duplicate the selected game into app storage. Unsupported
SAF providers fail rather than silently falling back to a recursive copy.
"""
from pathlib import Path
import sys

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "patchwork/apktool")
manifest = ROOT / "AndroidManifest.xml"
smali = ROOT / "smali" / "hj1.smali"
helper = ROOT / "smali" / "com" / "zky" / "zscripter" / "storage" / "SafDirectPath.smali"

if not manifest.is_file() or not smali.is_file():
    raise SystemExit("Expected Apktool-decoded AndroidManifest.xml and smali/hj1.smali")

xml = manifest.read_text(encoding="utf-8")
permission = '<uses-permission android:name="android.permission.MANAGE_EXTERNAL_STORAGE"/>'
if permission not in xml:
    marker = '<uses-permission android:name="android.permission.INTERNET"/>'
    if marker not in xml:
        raise SystemExit("Could not find manifest insertion point for all-files permission")
    xml = xml.replace(marker, marker + "\n    " + permission, 1)
    manifest.write_text(xml, encoding="utf-8")

# Request the Android 11+ special access from the app's first activity launch.
activity = ROOT / "smali" / "com" / "zky" / "zscripter" / "MainActivity.smali"
if not activity.is_file():
    raise SystemExit("Expected MainActivity.smali for startup permission request")
activity_source = activity.read_text(encoding="utf-8")
activity_anchor = "    invoke-super {p0, p1}, Lhd0;->onCreate(Landroid/os/Bundle;)V\n"
activity_patch = activity_anchor + """
    # Android 11+: open this app's All files access settings if permission is missing.
    sget v7, Landroid/os/Build$VERSION;->SDK_INT:I
    const/16 v8, 0x1e
    if-lt v7, v8, :sugoi_permission_check_done
    invoke-static {}, Landroid/os/Environment;->isExternalStorageManager()Z
    move-result v7
    if-nez v7, :sugoi_permission_check_done
    new-instance v7, Landroid/content/Intent;
    const-string v8, "android.settings.MANAGE_APP_ALL_FILES_ACCESS_PERMISSION"
    invoke-direct {v7, v8}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V
    const-string v8, "package"
    invoke-virtual {p0}, Landroid/app/Activity;->getPackageName()Ljava/lang/String;
    move-result-object v0
    const/4 v1, 0x0\n    invoke-static {v8, v0, v1}, Landroid/net/Uri;->fromParts(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)Landroid/net/Uri;
    move-result-object v0
    invoke-virtual {v7, v0}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;
    invoke-virtual {p0, v7}, Landroid/app/Activity;->startActivity(Landroid/content/Intent;)V
    :sugoi_permission_check_done
"""
if activity_source.count(activity_anchor) != 1:
    raise SystemExit("Expected exactly one MainActivity.onCreate insertion point")
activity.write_text(activity_source.replace(activity_anchor, activity_patch, 1), encoding="utf-8")

source = smali.read_text(encoding="utf-8")

# Resolve the SAF tree to a real local path before the staging folder is copied.
old_target = """    invoke-static {v9, v1}, Lhj0;->D(Ljava/io/File;Ljava/lang/String;)Ljava/io/File;

    move-result-object v12
"""
new_target = old_target + """
    # If this is a local external-storage SAF tree and the user has granted
    # all-files access, use its real path instead of the private staging path.
    # Do not overwrite v0: it still holds the gx3 storage manager used below.
    move-object/from16 v36, v14
    check-cast v36, Landroid/content/Context;
    move-object/from16 v37, v20
    check-cast v37, Landroid/net/Uri;
    invoke-static/range {v36 .. v37}, Lcom/zky/zscripter/storage/SafDirectPath;->resolve(Landroid/content/Context;Landroid/net/Uri;)Ljava/io/File;
    move-result-object v37
    if-eqz v37, :saf_direct_target_ready
    move-object/from16 v12, v37
    :saf_direct_target_ready
"""
if source.count(old_target) != 1:
    raise SystemExit(f"Expected exactly one target-file construction site; found {source.count(old_target)}")
source = source.replace(old_target, new_target, 1)

# Check free space on the selected destination, not always app-private storage.
# This matters when the SAF folder resolves to a large external-storage game.
old_capacity_target = """    move-object/from16 v37, v4

    move-object v4, v0

    move-object/from16 v0, v37
"""
new_capacity_target = """    move-object/from16 v37, v4

    # wa1.a uses this File only for its copy-space reservation check.
    # Folder import is now direct-access only; never reserve space for a duplicate.
    # Use a fixed /storage sentinel: some OEMs return /mnt/... from
    # getExternalStorageDirectory(), which misses wa1.d's /storage guard.
    new-instance v4, Ljava/io/File;
    const-string v0, "/storage/"
    invoke-direct {v4, v0}, Ljava/io/File;-><init>(Ljava/lang/String;)V

    move-object/from16 v0, v37
"""
if source.count(old_capacity_target) != 1:
    raise SystemExit(f"Expected exactly one capacity-check destination argument; found {source.count(old_capacity_target)}")
source = source.replace(old_capacity_target, new_capacity_target, 1)

# A direct path is already the game folder. Never invoke the recursive
# SAF->File copier from this folder-import coroutine. The Boolean result keeps
# the existing downstream success/cleanup handling, but only after resolution.
old_copy = """    :try_start_19
    invoke-virtual/range {v0 .. v9}, Ls73;->H(Landroid/content/Context;Landroid/net/Uri;Ljava/io/File;Ljava/lang/String;IJLe32;Lll0;)Ljava/lang/Object;

    move-result-object v0
"""
new_copy = """    :try_start_19
    # Direct-folder-only mode: there is deliberately no copy call here.
    invoke-static {v1, v2}, Lcom/zky/zscripter/storage/SafDirectPath;->resolve(Landroid/content/Context;Landroid/net/Uri;)Ljava/io/File;
    move-result-object v37
    const/4 v0, 0x0
    if-eqz v37, :saf_direct_import_result
    const/4 v0, 0x1
    :saf_direct_import_result
    invoke-static {v0}, Ljava/lang/Boolean;->valueOf(Z)Ljava/lang/Boolean;
    move-result-object v0
"""
if source.count(old_copy) != 1:
    raise SystemExit(f"Expected exactly one SAF copy call site; found {source.count(old_copy)}")
source = source.replace(old_copy, new_copy, 1)

# The folder is already present. Do not call mkdirs() on the user's original
# game directory; it is not a staging destination and must remain untouched.
old_mkdir = """    move-object v3, v12

    invoke-virtual {v3}, Ljava/io/File;->mkdirs()Z
"""
new_mkdir = """    move-object v3, v12

    # Direct mode must not create or modify the selected game directory.
"""
mkdir_count = source.count(old_mkdir)
if mkdir_count == 1:
    source = source.replace(old_mkdir, new_mkdir, 1)
elif mkdir_count == 0:
    # Some source revisions already omit mkdirs() at this point. Keep that
    # behavior; do not fail the entire APK build over an already-safe state.
    if "move-object v3, v12" not in source:
        raise SystemExit("Could not verify direct-folder destination assignment")
else:
    raise SystemExit(f"Expected at most one post-preflight mkdirs call; found {mkdir_count}")

# Avoid telling users that the original game folder is being copied.
old_progress = '    const-string v33, "Preparing folder copy…"' 
new_progress = '    const-string v33, "Using selected folder directly…"'
progress_count = source.count(old_progress)
if progress_count == 1:
    source = source.replace(old_progress, new_progress, 1)
elif progress_count == 0 and new_progress in source:
    # Already patched by a previous build/source revision.
    pass
else:
    # This APK revision may keep the progress text in a resource or use a
    # different localized label. The label is cosmetic; continue with the
    # functional direct-folder patch rather than blocking APK generation.
    print("Progress label not present in hj1.smali; leaving UI text unchanged.")

# The import result's cleanup flag must be false for /storage/... source folders;
# otherwise Sugoi would delete the user's original folder after import.
old_cleanup = """    const/4 v9, 0x1

    const/4 v10, 0x0

    const/4 v11, 0x0

    const/4 v12, 0x0
"""
new_cleanup = """    invoke-virtual {v6}, Ljava/io/File;->getAbsolutePath()Ljava/lang/String;
    move-result-object v0
    const-string v1, "/storage/"
    invoke-virtual {v0, v1}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v9
    if-eqz v9, :saf_cleanup_staged
    const/4 v9, 0x0
    goto :saf_cleanup_ready
    :saf_cleanup_staged
    const/4 v9, 0x1
    :saf_cleanup_ready

    const/4 v10, 0x0

    const/4 v11, 0x0

    const/4 v12, 0x0
"""
if source.count(old_cleanup) != 1:
    raise SystemExit(f"Expected exactly one staged-cleanup flag site; found {source.count(old_cleanup)}")
source = source.replace(old_cleanup, new_cleanup, 1)
smali.write_text(source, encoding="utf-8")

# The actual copy-space guard is wa1.d(File,long,e32). Skip the reserve
# only when the supplied destination is a verified direct external-storage path.
capacity = ROOT / "smali" / "wa1.smali"
if not capacity.is_file():
    raise SystemExit("Expected wa1.smali storage-capacity helper")
capacity_source = capacity.read_text(encoding="utf-8")
capacity_anchor = """    invoke-virtual {p0}, Ljava/lang/Object;->getClass()Ljava/lang/Class;

    const-wide/16 v0, 0x0
"""
capacity_patch = """    invoke-virtual {p0}, Ljava/lang/Object;->getClass()Ljava/lang/Class;

    # Direct external-storage folders need no import copy-space reservation.
    invoke-virtual {p0}, Ljava/io/File;->getAbsolutePath()Ljava/lang/String;
    move-result-object v0
    const-string v1, "/storage/"
    invoke-virtual {v0, v1}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v0
    if-eqz v0, :sugoi_capacity_check_normal
    return-void
    :sugoi_capacity_check_normal

    const-wide/16 v0, 0x0
"""
if capacity_source.count(capacity_anchor) != 1:
    raise SystemExit(f"Expected exactly one wa1.d capacity guard; found {capacity_source.count(capacity_anchor)}")
capacity.write_text(capacity_source.replace(capacity_anchor, capacity_patch, 1), encoding="utf-8")

helper.parent.mkdir(parents=True, exist_ok=True)
helper.write_text(r""".class public final Lcom/zky/zscripter/storage/SafDirectPath;
.super Ljava/lang/Object;
.source "SafDirectPath.java"

.method public static resolve(Landroid/content/Context;Landroid/net/Uri;)Ljava/io/File;
    .locals 12

    :try_start_0
    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I
    const/16 v1, 0x1e

    # Android 10 and older have no MANAGE_EXTERNAL_STORAGE API. They may still
    # access a SAF-selected local folder through legacy filesystem permissions,
    # so allow them to reach the canRead() check instead of rejecting them here.

    invoke-virtual {p1}, Landroid/net/Uri;->getAuthority()Ljava/lang/String;
    move-result-object v0
    const-string v1, "com.android.externalstorage.documents"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :return_null

    invoke-static {p1}, Landroid/provider/DocumentsContract;->getTreeDocumentId(Landroid/net/Uri;)Ljava/lang/String;
    move-result-object v0
    if-eqz v0, :return_null

    const-string v1, ":"
    invoke-virtual {v0, v1}, Ljava/lang/String;->indexOf(Ljava/lang/String;)I
    move-result v2
    if-lez v2, :return_null

    const/4 v3, 0x0
    invoke-virtual {v0, v3, v2}, Ljava/lang/String;->substring(II)Ljava/lang/String;
    move-result-object v4
    add-int/lit8 v3, v2, 0x1
    invoke-virtual {v0, v3}, Ljava/lang/String;->substring(I)Ljava/lang/String;
    move-result-object v5

    const-string v6, "primary"
    invoke-virtual {v6, v4}, Ljava/lang/String;->equalsIgnoreCase(Ljava/lang/String;)Z
    move-result v6
    if-eqz v6, :secondary_volume

    invoke-static {}, Landroid/os/Environment;->getExternalStorageDirectory()Ljava/io/File;
    move-result-object v7
    goto :base_ready

    :secondary_volume
    new-instance v7, Ljava/io/File;
    const-string v8, "/storage"
    invoke-direct {v7, v8, v4}, Ljava/io/File;-><init>(Ljava/lang/String;Ljava/lang/String;)V

    :base_ready
    # Keep the user-visible /storage/... path for File APIs and native engines.
    # Validate using canonical paths below, but don't return the canonical path:
    # Android may resolve emulated storage symlinks to /mnt/user/... which
    # breaks the /storage direct-path and cleanup checks in the importer.
    move-object v6, v7
    invoke-virtual {v7}, Ljava/io/File;->getCanonicalFile()Ljava/io/File;
    move-result-object v7
    new-instance v8, Ljava/io/File;
    invoke-direct {v8, v7, v5}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {v8}, Ljava/io/File;->getCanonicalFile()Ljava/io/File;
    move-result-object v8

    invoke-virtual {v7}, Ljava/io/File;->getPath()Ljava/lang/String;
    move-result-object v9
    invoke-virtual {v8}, Ljava/io/File;->getPath()Ljava/lang/String;
    move-result-object v10

    invoke-virtual {v8, v7}, Ljava/io/File;->equals(Ljava/lang/Object;)Z
    move-result v11
    if-nez v11, :inside_root

    new-instance v11, Ljava/lang/StringBuilder;
    invoke-direct {v11}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v11, v9}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v0, "/"
    invoke-virtual {v11, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v11}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-virtual {v10, v0}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v11
    if-eqz v11, :return_null

    :inside_root
    invoke-virtual {v8}, Ljava/io/File;->exists()Z
    move-result v0
    if-eqz v0, :return_null
    invoke-virtual {v8}, Ljava/io/File;->isDirectory()Z
    move-result v0
    if-eqz v0, :return_null
    # Prefer the explicit all-files access grant over File.canRead().
    # Android builds can report canRead=false for a SAF-selected path even
    # after the user enabled MANAGE_EXTERNAL_STORAGE. In that case the path
    # is still the correct native filesystem path and should not fall back
    # into a multi-gigabyte staging copy.
    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I
    const/16 v1, 0x1e
    if-lt v0, v1, :saf_check_readable_fallback
    invoke-static {}, Landroid/os/Environment;->isExternalStorageManager()Z
    move-result v0
    if-eqz v0, :saf_check_readable_fallback
    goto :saf_path_access_confirmed
    :saf_check_readable_fallback
    invoke-virtual {v8}, Ljava/io/File;->canRead()Z
    move-result v0
    if-eqz v0, :return_null
    :saf_path_access_confirmed
    # Return the absolute, non-canonical path rooted at /storage. The
    # canonical v8 above was only used to verify containment and readability.
    new-instance v0, Ljava/io/File;
    invoke-direct {v0, v6, v5}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->getAbsoluteFile()Ljava/io/File;
    move-result-object v0
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_all
    return-object v0

    :return_null
    const-string v0, "SugoiSafPath"
    const-string v1, "Direct SAF path unavailable; importer would otherwise fall back to copying"
    invoke-static {v0, v1}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I
    const/4 v0, 0x0
    return-object v0

    :catch_all
    move-exception v0
    const-string v1, "SugoiSafPath"
    const-string v2, "Direct SAF path resolution threw an exception"
    invoke-static {v1, v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    const/4 v0, 0x0
    return-object v0
.end method
""", encoding="utf-8")

print("Patched folder importer for direct-filesystem-only access: no game-folder copy fallback and no duplicate-space reservation.")

# Keep the diagnostic patch in the workflow-triggered source set.
