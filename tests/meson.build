pytests = [
    ['test_cmb_headless.py', 30],
    ['test_cmb_mcp.py', 180],
    ['test_cmb_mcp_state.py', 30],
    ['test_cmb_agent_dialog.py', 60],
    ['test_cmb_object.py', 30],
    ['test_code_edit.py', 180],
    ['test_elements.py', 120],
    ['test_links.py', 120],
    ['test_start.py', 300],
    ['test_acceptance.py', 120],
    ['test_cmb_quit.py', 30],
    ['test_import_export.py', 120],
    ['test_merengue_xml.py', 30],
    ['test_project_catalogs.py', 30],
    ['test_undo_redo.py', 30],
    ['test_cmb_window.py', 180],
    ['test_cmb_workbench.py', 400],
]

test('Ensuring dev env', files(meson.global_source_root() / 'tools' / 'cmb_init_dev.py'), is_parallel: false)

# These start the application, which runs only once for each session bus
application = ['test_acceptance.py', 'test_start.py', 'test_cmb_window.py', 'test_cmb_workbench.py']

foreach data: pytests
    test('Pytest @0@'.format(data[0]), files(data[0]), timeout: data[1], is_parallel: data[0] not in application)
endforeach