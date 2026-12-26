#!/usr/bin/env python3
"""Generate GPR1.xcodeproj/project.pbxproj from the source tree (deterministic object IDs).

Every .swift file under GPR1/ is compiled into the app target; GPR1/Resources/Assets.xcassets is the
resource bundle and GPR1/Resources/Info.plist is merged with the generated Info.plist keys.
Re-run after adding or removing files:  python3 tools/gen_xcodeproj.py
"""
import hashlib
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC = 'GPR1'
BUNDLE_ID = 'com.gpr1.app'


def oid(*parts):
    return hashlib.sha1('/'.join(parts).encode()).hexdigest()[:24].upper()


def q(s):
    return s if s.replace('_', '').replace('.', '').replace('/', '').isalnum() else '"%s"' % s.replace('"', '\\"')


def main():
    swift, groups = [], {}
    for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, SRC)):
        dirnames[:] = sorted(d for d in dirnames if not d.endswith('.xcassets'))
        rel = os.path.relpath(dirpath, ROOT)
        entries = [d for d in dirnames] + sorted(filenames)
        groups[rel] = entries
        for f in sorted(filenames):
            if f.endswith('.swift'):
                swift.append(os.path.join(rel, f))
        if os.path.isdir(os.path.join(dirpath, 'Assets.xcassets')):
            groups[rel] = sorted(set(entries + ['Assets.xcassets']))

    objs = []
    file_refs = {}
    for path in swift:
        file_refs[path] = oid('ref', path)
        objs.append(f'{file_refs[path]} = {{isa = PBXFileReference; lastKnownFileType = sourcecode.swift; '
                    f'path = {q(os.path.basename(path))}; sourceTree = "<group>"; }};')
    assets = os.path.join(SRC, 'Resources', 'Assets.xcassets')
    plist = os.path.join(SRC, 'Resources', 'Info.plist')
    file_refs[assets] = oid('ref', assets)
    file_refs[plist] = oid('ref', plist)
    objs.append(f'{file_refs[assets]} = {{isa = PBXFileReference; lastKnownFileType = folder.assetcatalog; '
                f'path = Assets.xcassets; sourceTree = "<group>"; }};')
    objs.append(f'{file_refs[plist]} = {{isa = PBXFileReference; lastKnownFileType = text.plist.xml; '
                f'path = Info.plist; sourceTree = "<group>"; }};')
    app_ref = oid('ref', 'product')
    objs.append(f'{app_ref} = {{isa = PBXFileReference; explicitFileType = wrapper.application; '
                f'includeInIndex = 0; path = GPR1.app; sourceTree = BUILT_PRODUCTS_DIR; }};')

    build_files = {}
    for path in swift + [assets]:
        build_files[path] = oid('build', path)
        objs.append(f'{build_files[path]} = {{isa = PBXBuildFile; fileRef = {file_refs[path]}; }};')

    # groups
    group_ids = {rel: oid('group', rel) for rel in groups}
    for rel, entries in groups.items():
        children = []
        for e in entries:
            p = os.path.join(rel, e)
            if p in group_ids:
                children.append(group_ids[p])
            elif p in file_refs:
                children.append(file_refs[p])
        objs.append(f'{group_ids[rel]} = {{isa = PBXGroup; children = ({", ".join(children)}, ); '
                    f'path = {q(os.path.basename(rel))}; sourceTree = "<group>"; }};')
    products = oid('group', 'Products')
    objs.append(f'{products} = {{isa = PBXGroup; children = ({app_ref}, ); name = Products; sourceTree = "<group>"; }};')
    main_group = oid('group', 'main')
    objs.append(f'{main_group} = {{isa = PBXGroup; children = ({group_ids[SRC]}, {products}, ); sourceTree = "<group>"; }};')

    # phases
    src_phase, res_phase, fw_phase = oid('phase', 'src'), oid('phase', 'res'), oid('phase', 'fw')
    objs.append(f'{src_phase} = {{isa = PBXSourcesBuildPhase; buildActionMask = 2147483647; files = '
                f'({", ".join(build_files[p] for p in swift)}, ); runOnlyForDeploymentPostprocessing = 0; }};')
    objs.append(f'{res_phase} = {{isa = PBXResourcesBuildPhase; buildActionMask = 2147483647; files = '
                f'({build_files[assets]}, ); runOnlyForDeploymentPostprocessing = 0; }};')
    objs.append(f'{fw_phase} = {{isa = PBXFrameworksBuildPhase; buildActionMask = 2147483647; files = ( ); '
                f'runOnlyForDeploymentPostprocessing = 0; }};')

    # build configurations
    common = {
        'ALWAYS_SEARCH_USER_PATHS': 'NO', 'CLANG_ENABLE_MODULES': 'YES', 'CLANG_ENABLE_OBJC_ARC': 'YES',
        'ENABLE_STRICT_OBJC_MSGSEND': 'YES', 'GCC_C_LANGUAGE_STANDARD': 'gnu17', 'IPHONEOS_DEPLOYMENT_TARGET': '17.0',
        'SDKROOT': 'iphoneos', 'SWIFT_VERSION': '5.0', 'MTL_FAST_MATH': 'YES',
    }
    debug = dict(common, DEBUG_INFORMATION_FORMAT='dwarf', ENABLE_TESTABILITY='YES', GCC_OPTIMIZATION_LEVEL='0',
                 ONLY_ACTIVE_ARCH='YES', SWIFT_ACTIVE_COMPILATION_CONDITIONS='DEBUG', SWIFT_OPTIMIZATION_LEVEL='-Onone')
    release = dict(common, DEBUG_INFORMATION_FORMAT='"dwarf-with-dsym"', SWIFT_COMPILATION_MODE='wholemodule',
                   SWIFT_OPTIMIZATION_LEVEL='-O', VALIDATE_PRODUCT='YES')
    target = {
        'ASSETCATALOG_COMPILER_APPICON_NAME': 'AppIcon', 'ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME': 'AccentColor',
        'CODE_SIGN_STYLE': 'Automatic', 'CURRENT_PROJECT_VERSION': '1', 'MARKETING_VERSION': '1.0',
        'ENABLE_PREVIEWS': 'YES', 'GENERATE_INFOPLIST_FILE': 'YES', 'INFOPLIST_FILE': f'{SRC}/Resources/Info.plist',
        'INFOPLIST_KEY_CFBundleDisplayName': '"GPR-1"',
        'INFOPLIST_KEY_LSApplicationCategoryType': '"public.app-category.utilities"',
        'INFOPLIST_KEY_NSBluetoothAlwaysUsageDescription':
            '"Connects to the GPR-1 radar for control, status and positioning."',
        'INFOPLIST_KEY_NSLocalNetworkUsageDescription':
            '"Streams live radar data from the GPR-1 over its Wi-Fi network."',
        'INFOPLIST_KEY_UIApplicationSceneManifest_Generation': 'YES',
        'INFOPLIST_KEY_UILaunchScreen_Generation': 'YES',
        'INFOPLIST_KEY_UISupportedInterfaceOrientations_iPhone':
            '"UIInterfaceOrientationPortrait UIInterfaceOrientationLandscapeLeft UIInterfaceOrientationLandscapeRight"',
        'INFOPLIST_KEY_UISupportedInterfaceOrientations_iPad':
            '"UIInterfaceOrientationPortrait UIInterfaceOrientationPortraitUpsideDown UIInterfaceOrientationLandscapeLeft UIInterfaceOrientationLandscapeRight"',
        'LD_RUNPATH_SEARCH_PATHS': '"$(inherited) @executable_path/Frameworks"',
        'PRODUCT_BUNDLE_IDENTIFIER': BUNDLE_ID, 'PRODUCT_NAME': '"$(TARGET_NAME)"',
        'SWIFT_EMIT_LOC_STRINGS': 'YES', 'TARGETED_DEVICE_FAMILY': '"1,2"',
    }

    def cfg(name, settings, key):
        i = oid('cfg', key, name)
        body = ' '.join(f'{k} = {v};' for k, v in sorted(settings.items()))
        objs.append(f'{i} = {{isa = XCBuildConfiguration; buildSettings = {{ {body} }}; name = {name}; }};')
        return i

    proj_cfgs = [cfg('Debug', debug, 'proj'), cfg('Release', release, 'proj')]
    tgt_cfgs = [cfg('Debug', target, 'tgt'), cfg('Release', target, 'tgt')]
    proj_list, tgt_list = oid('list', 'proj'), oid('list', 'tgt')
    for lid, cs in ((proj_list, proj_cfgs), (tgt_list, tgt_cfgs)):
        objs.append(f'{lid} = {{isa = XCConfigurationList; buildConfigurations = ({", ".join(cs)}, ); '
                    f'defaultConfigurationIsVisible = 0; defaultConfigurationName = Release; }};')

    tgt = oid('target', 'GPR1')
    objs.append(f'{tgt} = {{isa = PBXNativeTarget; buildConfigurationList = {tgt_list}; buildPhases = '
                f'({src_phase}, {fw_phase}, {res_phase}, ); buildRules = ( ); dependencies = ( ); name = GPR1; '
                f'productName = GPR1; productReference = {app_ref}; productType = "com.apple.product-type.application"; }};')
    proj = oid('project')
    objs.append(f'{proj} = {{isa = PBXProject; attributes = {{ BuildIndependentTargetsInParallel = 1; '
                f'LastSwiftUpdateCheck = 1600; LastUpgradeCheck = 1600; }}; buildConfigurationList = {proj_list}; '
                f'compatibilityVersion = "Xcode 14.0"; developmentRegion = en; hasScannedForEncodings = 0; '
                f'knownRegions = (en, Base, ); mainGroup = {main_group}; productRefGroup = {products}; '
                f'projectDirPath = ""; projectRoot = ""; targets = ({tgt}, ); }};')

    out = ['// !$*UTF8*$!', '{', '\tarchiveVersion = 1;', '\tclasses = {', '\t};', '\tobjectVersion = 56;',
           '\tobjects = {'] + ['\t\t' + o for o in objs] + ['\t};', f'\trootObject = {proj};', '}', '']
    pdir = os.path.join(ROOT, 'GPR1.xcodeproj')
    os.makedirs(pdir, exist_ok=True)
    open(os.path.join(pdir, 'project.pbxproj'), 'w').write('\n'.join(out))
    print(f'wrote GPR1.xcodeproj: {len(swift)} Swift files')


if __name__ == '__main__':
    main()
