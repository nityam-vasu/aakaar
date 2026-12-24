moduledir = join_paths(modulesdir, 'aakaar', 'app')

gnome.compile_resources('app',
  'app.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
)

gnome.compile_resources('help',
  'help.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
)

conf = configuration_data()
conf.set('VERSION', app_version)
conf.set('PYTHON', python_bin.full_path())
conf.set('localedir', localedir)
conf.set('pkgdatadir', pkgdatadir)
conf.set('merenguedir', merenguedir)

configure_file(
  input: 'aakaar.in',
  output: 'aakaar',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir')
)

install_data([
    '__init__.py',
    'cmb_agent_dialog.py',
    'cmb_application.py',
    'cmb_code_editor.py',
    'cmb_elements_panel.py',
    'cmb_help_window.py',
    'cmb_np_dialog.py',
    'cmb_error_dialog.py',
    'cmb_links_view.py',
    'cmb_palette.py',
    'cmb_picture.py',
    'cmb_scrolled_window.py',
    'cmb_start_page.py',
    'cmb_starters.py',
    'cmb_tutor.py',
    'cmb_tutorial.py',
    'cmb_window.py',
    'cmb_workbench.py',
    ],
    install_dir: moduledir)