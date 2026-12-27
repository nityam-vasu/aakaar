moduledir = join_paths(modulesdir, 'aakaar')
merenguedir = join_paths(moduledir, 'priv')

gnome.compile_resources('aakaar',
  'aakaar.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
)

conf = configuration_data()
conf.set('VERSION', app_version)
conf.set('fileformatversion', fileformatversion)
conf.set('pkgdatadir', pkgdatadir)
conf.set('merenguedir', merenguedir)
conf.set('catalogsdir', catalogsdir)
conf.set('privateaakaardir', privateaakaardir)
conf.set('PYTHON', python_bin.full_path())

configure_file(
  input: 'config.py.in',
  output: 'config.py',
  configuration: conf,
  install: true,
  install_dir: moduledir
)

configure_file(
  input: 'aakaar-mcp.in',
  output: 'aakaar-mcp',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x'
)

install_data([
    '__init__.py',
    'aakaar_accessible_editor.py',
    'aakaar_backup.py',
    'aakaar_base.py',
    'aakaar_base_file_monitor.py',
    'aakaar_binding_popover.py',
    'aakaar_assistant.py',
    'aakaar_attachment.py',
    'aakaar_blueprint.py',
    'aakaar_boards.py',
    'aakaar_contents.py',
    'aakaar_compare.py',
    'aakaar_context_menu.py',
    'aakaar_css.py',
    'aakaar_css_editor.py',
    'aakaar_db.py',
    'aakaar_db_inspector.py',
    'aakaar_db_profile.py',
    'aakaar_file_status_bar.py',
    'aakaar_fill.py',
    'aakaar_fill_editor.py',
    'aakaar_dependencies.py',
    'aakaar_export.py',
    'aakaar_fragment_editor.py',
    'aakaar_graphics_offload.py',
    'aakaar_gresource.py',
    'aakaar_gresource_editor.py',
    'aakaar_layout_property.py',
    'aakaar_library_info.py',
    'aakaar_library_row.py',
    'aakaar_list_error.py',
    'aakaar_list_view.py',
    'aakaar_mcp_server.py',
    'aakaar_mcp_state.py',
    'aakaar_mcp_tools.py',
    'aakaar_messages.py',
    'aakaar_message_notification_view.py',
    'aakaar_notes.py',
    'aakaar_notification.py',
    'aakaar_notification_list_row.py',
    'aakaar_notification_list_view.py',
    'aakaar_object.py',
    'aakaar_object_data.py',
    'aakaar_object_data_editor.py',
    'aakaar_actions_editor.py',
    'aakaar_advanced_editor.py',
    'aakaar_bundle_editor.py',
    'aakaar_form.py',
    'aakaar_linked_values.py',
    'aakaar_links.py',
    'aakaar_links_editor.py',
    'aakaar_design_editor.py',
    'aakaar_look.py',
    'aakaar_margin_editor.py',
    'aakaar_placement.py',
    'aakaar_plain_events.py',
    'aakaar_plain_names.py',
    'aakaar_object_editor.py',
    'aakaar_object_property_editor.py',
    'aakaar_base_objects.py',
    'aakaar_path.py',
    'aakaar_picture.py',
    'aakaar_poll_notification_view.py',
    'aakaar_poll_option_check.py',
    'aakaar_project.py',
    'aakaar_live_watch.py',
    'aakaar_project_watch.py',
    'aakaar_project_settings.py',
    'aakaar_property.py',
    'aakaar_property_info.py',
    'aakaar_property_label.py',
    'aakaar_providers.py',
    'aakaar_signal_editor.py',
    'aakaar_starter_code.py',
    'aakaar_starters.py',
    'aakaar_tree_expander.py',
    'aakaar_type_chooser.py',
    'aakaar_type_chooser_popover.py',
    'aakaar_type_chooser_widget.py',
    'aakaar_suggestions.py',
    'aakaar_take_back.py',
    'aakaar_text_popover.py',
    'aakaar_app_style.py',
    'aakaar_app_style_editor.py',
    'aakaar_css_colors.py',
    'aakaar_checks.py',
    'aakaar_long_texts.py',
    'aakaar_small_screens.py',
    'aakaar_steps.py',
    'aakaar_stream.py',
    'aakaar_own_templates.py',
    'aakaar_small_screen_editor.py',
    'aakaar_type_info.py',
    'aakaar_ui.py',
    'aakaar_ui_editor.py',
    'aakaar_ui_property_editor.py',
    'aakaar_ui_requires_editor.py',
    'aakaar_update.py',
    'aakaar_version_notification_view.py',
    'aakaar_value_links.py',
    'aakaar_version_picture.py',
    'aakaar_versions.py',
    'aakaar_view.py',
    'aakaar_zoom.py',
    'constants.py',
    'utils.py',
      'providers.json',
  ],
    install_dir: moduledir)

install_subdir('../templates', install_dir: pkgdatadir)

subdir('private')
subdir('control')
subdir('merengue')
subdir('mrg_command')
subdir('app')
