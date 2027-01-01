import logging
from typing import TYPE_CHECKING

from safe_result import Err, Ok

from uv_upx.services.dependencies_from_project import get_dependencies_from_project
from uv_upx.services.dependency_up.handle_groups import handle_py_projects_v2
from uv_upx.services.dependency_up.models.update_options import DependencyUpdateOptions
from uv_upx.services.get_all_pyprojects import get_all_pyprojects_by_project_root_path
from uv_upx.services.local_segments.exceptions import NonEmptyLocalSegmentsError
from uv_upx.services.normalize_paths import get_and_check_path_to_uv_lock
from uv_upx.services.parse_v2.change_pinned_constraints import change_pinned_constraints
from uv_upx.services.parse_v2.collect_dependencies import collect_top_level_dependencies
from uv_upx.services.run_report import RunReport, RunStatus
from uv_upx.services.toml import toml_load
from uv_upx.services.updater.finalize_updating import finalize_updating
from uv_upx.services.updater.rollback_updater import RollbackData, rollback_updater
from uv_upx.services.updater.update_lock_file import update_lock_file
from uv_upx.services.upgrade_profile import UpgradeProfile

if TYPE_CHECKING:
    import pathlib

    from uv_upx.services.parse_v2.collect_dependencies import CollectedTopLevelDependencies
    from uv_upx.services.updater.options import UpdaterOptions

LOCAL_SEGMENTS_MESSAGE = " ".join(
    (
        "Cannot proceed with pinned profile because there are local segments present.",
        "We rollback and try again with pinning constraints with local segments.",
    ),
)


def _update_lock_file_with_fallback(
    *,
    project_root_path: pathlib.Path,
    collected_top_level_dependencies: CollectedTopLevelDependencies,
    rollback_data: RollbackData,
    options: UpdaterOptions,
    report: RunReport,
) -> None:
    """Update `uv.lock`. Raise on failure."""
    logger = logging.getLogger(__name__)

    match update_lock_file(
        project_root_path,
        report=report,
    ):
        case Ok():
            pass
        case Err(NonEmptyLocalSegmentsError()):
            # Note: Workaround for dependencies with local segments.
            logger.error(LOCAL_SEGMENTS_MESSAGE)

            rollback_updater(
                rollback_data=rollback_data,
                #
                no_sync=options.no_sync or options.dry_run,
                #
                report=report,
            )

            change_pinned_constraints(
                collected_top_level_dependencies=collected_top_level_dependencies,
                is_ignore_local_segments=True,
                relax_pinned=options.profile is UpgradeProfile.WITH_PINNED,
            )

            update_lock_file(
                project_root_path,
                report=report,
            ).unwrap()

        case Err(e):
            raise e


def _apply_updates(
    *,
    project_root_path: pathlib.Path,
    collected_top_level_dependencies: CollectedTopLevelDependencies,
    rollback_data: RollbackData,
    options: UpdaterOptions,
    report: RunReport,
) -> bool:
    """Update the lock file and the pyproject.toml files. Raise on failure.

    Return `False`, if there are no important changes.
    """
    logger = logging.getLogger(__name__)

    if options.profile is UpgradeProfile.WITH_PINNED:
        change_pinned_constraints(
            collected_top_level_dependencies=collected_top_level_dependencies,
        )

    _update_lock_file_with_fallback(
        project_root_path=project_root_path,
        collected_top_level_dependencies=collected_top_level_dependencies,
        rollback_data=rollback_data,
        options=options,
        report=report,
    )

    dependencies_registry = get_dependencies_from_project(workdir=project_root_path)

    changes = handle_py_projects_v2(
        collected_top_level_dependencies=collected_top_level_dependencies,
        dependencies_registry=dependencies_registry,
        #
        verbose=options.verbose,
        #
        interactive=options.interactive,
        #
        update_options=DependencyUpdateOptions(
            profile=options.profile,
            keep_unconstrained=options.keep_unconstrained,
        ),
    )
    report.add_changes(changes)
    if not changes:
        return False

    logger.info("Updated pyproject.toml files successfully.")

    finalize_updating(
        project_root_path,
        options=options,
        report=report,
    ).unwrap()

    return True


def run_updater(
    *,
    project_root_path: pathlib.Path,
    #
    options: UpdaterOptions,
) -> bool:
    """Orchestrates dependency updates with rollback on failure.

    Return `False`, if the update or the rollback failed.
    """
    logger = logging.getLogger(__name__)

    uv_lock_path = get_and_check_path_to_uv_lock(project_root_path)
    uv_lock_data = toml_load(uv_lock_path)

    py_projects = get_all_pyprojects_by_project_root_path(project_root_path)
    if options.verbose:
        logger.info("Found %d pyproject.toml files in the workspace.", len(py_projects.items))
        for py_project in py_projects.items:
            logger.info("  %s", py_project.path.as_uri())

    rollback_data = RollbackData.from_parts(
        uv_lock_path=uv_lock_path,
        uv_lock_data=uv_lock_data,
        #
        py_projects=py_projects,
    )

    is_rollback_needed = options.dry_run
    rollback_message = "Rolling back to previous state because dry run is enabled."

    collected_top_level_dependencies = collect_top_level_dependencies(
        project_root_path=project_root_path,
        #
        preserve_original_package_names=options.preserve_original_package_names,
    )

    report = RunReport(project_root_path=project_root_path, json_output=options.json_output)
    is_updated = False

    try:
        is_updated = _apply_updates(
            project_root_path=project_root_path,
            collected_top_level_dependencies=collected_top_level_dependencies,
            rollback_data=rollback_data,
            options=options,
            report=report,
        )
    # Any failure must lead to the rollback, so all exceptions are caught (and logged with the traceback).
    except Exception as e:
        msg = f"Failed to update dependencies: '{type(e)}:{e}' Rolling back to previous state."
        logger.exception(msg)
        is_rollback_needed = True
        rollback_message = msg
        report.error = str(e)
    # Ctrl-C is no `Exception`: restore the files, then stop as the user asked.
    except BaseException:
        _final_rollback(rollback_data, options, "Interrupted. Rolled back to previous state.", report)
        raise
    else:
        if not is_updated:
            msg = "No important changes detected. Rolling back to previous state."
            logger.info(msg)
            is_rollback_needed = True
            rollback_message = msg

    if options.dry_run:
        rollback_message = "Dry run enabled, rolling back to previous state."
        is_rollback_needed = True

    if is_rollback_needed:
        _final_rollback(rollback_data, options, rollback_message, report)

    if options.json_output:
        _print_report(report, options, is_updated=is_updated)

    return report.error is None


def _final_rollback(
    rollback_data: RollbackData,
    options: UpdaterOptions,
    rollback_message: str,
    report: RunReport,
) -> None:
    """Restore the files at the end of the run. A failure is logged and reported, not raised."""
    logger = logging.getLogger(__name__)

    try:
        rollback_updater(
            rollback_data=rollback_data,
            # A dry run never synced, so the environment is still as it was.
            no_sync=options.no_sync or options.dry_run,
            #
            report=report,
        )
        report.rolled_back = True
        logger.info(rollback_message)
    except Exception as e:
        msg = f"Failed to rollback: '{e}'"
        logger.exception(msg)
        report.error = report.error or msg


def _print_report(report: RunReport, options: UpdaterOptions, *, is_updated: bool) -> None:
    if report.error is not None:
        report.status = RunStatus.FAILED
    elif options.dry_run:
        report.status = RunStatus.DRY_RUN
    elif is_updated:
        report.status = RunStatus.UPDATED
    print(report.model_dump_json(indent=2))
