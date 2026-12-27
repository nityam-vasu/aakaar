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
    'aakaar_agent_changes_dialog.py',
    'aakaar_checks_dialog.py',
    'aakaar_export_picture_dialog.py',
    'aakaar_history_button.py',
    'aakaar_note_dialog.py',
    'aakaar_suggestions_dialog.py',
    'aakaar_template_dialogs.py',
    'aakaar_screen_button.py',
    'aakaar_agent_common.py',
    'aakaar_agent_dialog.py',
    'aakaar_agent_panel.py',
    'aakaar_application.py',
    'aakaar_changes_view.py',
    'aakaar_choice_page.py',
    'aakaar_service_button.py',
    'aakaar_code_editor.py',
    'aakaar_elements_panel.py',
    'aakaar_help_window.py',
    'aakaar_np_dialog.py',
    'aakaar_error_dialog.py',
    'aakaar_links_view.py',
    'aakaar_palette.py',
    'aakaar_picture.py',
    'aakaar_review_dialog.py',
    'aakaar_scrolled_window.py',
    'aakaar_start_page.py',
    'aakaar_starter_code_dialog.py',
    'aakaar_tutor.py',
    'aakaar_tutorial.py',
    'aakaar_window.py',
    'aakaar_workbench.py',
    ],
    install_dir: moduledir)