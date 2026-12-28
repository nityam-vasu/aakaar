# Changed by the Aakaar developers, 2026
pytests = [
    ['test_aakaar_headless.py', 30],
    ['test_aakaar_mcp.py', 180],
    ['test_aakaar_mcp_state.py', 30],
    ['test_aakaar_agent_dialog.py', 60],
    ['test_aakaar_assistant.py', 60],
    ['test_backup.py', 60],
    ['test_copy.py', 120],
    ['test_starter_code.py', 120],
    ['test_app_style.py', 240],
    ['test_canvas_editing.py', 240],
    ['test_design_page.py', 240],
    ['test_fill.py', 120],
    ['test_take_back.py', 240],
    ['test_versions.py', 180],
    ['test_aakaar_object.py', 30],
    ['test_code_edit.py', 180],
    ['test_elements.py', 120],
    ['test_links.py', 120],
    ['test_moving.py', 120],
    ['test_agent_requests.py', 240],
    ['test_speed.py', 240],
    ['test_reuse.py', 240],
    ['test_screens.py', 240],
    ['test_start.py', 300],
    ['test_acceptance.py', 120],
    ['test_aakaar_quit.py', 30],
    ['test_import_export.py', 120],
    ['test_merengue_xml.py', 30],
    ['test_project_catalogs.py', 30],
    ['test_undo_redo.py', 30],
    ['test_aakaar_window.py', 180],
    ['test_aakaar_workbench.py', 400],
]

test('Ensuring dev env', files(meson.global_source_root() / 'tools' / 'aakaar_init_dev.py'), is_parallel: false)

# These start the application, which runs only once for each session bus
application = ['test_acceptance.py', 'test_start.py', 'test_aakaar_window.py', 'test_aakaar_workbench.py']

foreach data: pytests
    test('Pytest @0@'.format(data[0]), files(data[0]), timeout: data[1], is_parallel: data[0] not in application)
endforeach