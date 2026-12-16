python_dep = python_bin.dependency(embed: true)
cf_dep = dependency('appleframeworks', modules: ['CoreFoundation'])
cat = find_program('cat')

custom_target('cambalache.py',
  command: [ cat, '@INPUT@' ],
  capture: true,
  input: files(['gtk_launcher.py', 'cambalache.py']),
  output: 'cambalache.py',
  install: true,
  install_dir: pkgdatadir,
  install_mode: 'rwxr-xr-x',
)

custom_target('merengue.py',
  command: [ cat, '@INPUT@' ],
  capture: true,
  input: files(['gtk_launcher.py', 'merengue.py']),
  output: 'merengue.py',
  install: true,
  install_dir: pkgdatadir,
  install_mode: 'rwxr-xr-x',
)

executable('cambalache-bin',
  'python-launcher.c',
  c_args: '-DLAUNCHER_SCRIPT_KEY="CambalacheLauncherScript"',
  dependencies: [cf_dep, python_dep],
  install: true
)

executable('merengue',
  'python-launcher.c',
  c_args: '-DLAUNCHER_SCRIPT_KEY="MerengueLauncherScript"',
  dependencies: [cf_dep, python_dep],
  install: true
)