import logging
from typing import TYPE_CHECKING

from safe_result import Err, Ok, safe_with

from uv_upx.services.local_segments.exceptions import NonEmptyLocalSegmentsError
from uv_upx.services.normalize_paths import get_and_check_path_to_uv_lock
from uv_upx.services.run_uv_related import UnresolvedDependencyError, UvSyncMode, run_uv_lock, run_uv_sync
from uv_upx.services.upgrade_profile import UpgradeProfile

if TYPE_CHECKING:
    import pathlib

    from uv_upx.services.run_report import RunReport
    from uv_upx.services.updater.options import UpdaterOptions


# noinspection PyTypeChecker
@safe_with(UnresolvedDependencyError, NonEmptyLocalSegmentsError)
def finalize_updating(
    project_root_path: pathlib.Path,
    *,
    options: UpdaterOptions,
    #
    report: RunReport | None = None,
) -> None:
    logger = logging.getLogger(__name__)

    if options.dry_run:
        logger.info("Dry run. No changes were made.")
        return

    if options.profile == UpgradeProfile.WITH_PINNED or options.interactive:
        uv_lock_path = get_and_check_path_to_uv_lock(project_root_path)
        uv_lock_path.unlink(missing_ok=True)

    if options.no_sync:
        match run_uv_lock(
            workdir=project_root_path,
            report=report,
        ):
            case Ok():
                pass
            case Err(e):
                logging.getLogger(__name__).error(e)

        logger.info("Updated uv.lock successfully.")
    else:
        # Because we want to re-check that all is ok.
        run_uv_sync(
            workdir=project_root_path,
            uv_sync_mode=UvSyncMode.DEFAULT,
            report=report,
        )
        logger.info("Synced dependencies successfully with updating uv.lock.")
