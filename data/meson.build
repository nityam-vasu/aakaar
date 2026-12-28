# Changed by the Aakaar developers, 2026
datadir = get_option('datadir')

desktop_file = i18n.merge_file(
  input: 'io.github.nityam_vasu.Aakaar.desktop.in',
  output: 'io.github.nityam_vasu.Aakaar.desktop',
  type: 'desktop',
  po_dir: '../po',
  install: true,
  install_dir: join_paths(datadir, 'applications')
)

appstream_file = i18n.merge_file(
  input: 'io.github.nityam_vasu.Aakaar.metainfo.xml.in',
  output: 'io.github.nityam_vasu.Aakaar.metainfo.xml',
  po_dir: '../po',
  install: true,
  install_dir: join_paths(datadir, 'metainfo')
)

desktop_file_validate = find_program('desktop-file-validate', required: false)
if desktop_file_validate.found()
  test('Validating desktop file', desktop_file_validate, args: [desktop_file])
endif

appstreamcli = find_program('appstreamcli', required: false, disabler: true)
test('Validate appstream file', appstreamcli,
     args: ['validate', '--no-net', '--explain', appstream_file])

compile_schemas = find_program('glib-compile-schemas', required: false, disabler: true)
test('Validate schema file',
     compile_schemas,
     args: ['--strict', '--dry-run', meson.current_source_dir()])


install_data('io.github.nityam_vasu.Aakaar.mime.xml',
    install_dir: join_paths(datadir, 'mime', 'packages')
)

install_data('io.github.nityam_vasu.Aakaar.gschema.xml',
  install_dir: join_paths(datadir, 'glib-2.0', 'schemas')
)

subdir('icons')