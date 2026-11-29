"""Android Storage Access Framework picker for FORE TOOLS VID.

SAF work may be invoked from Android's activity-result callback.  All callbacks
that update Kivy widgets are therefore scheduled onto Kivy's main thread.
"""
import os
import re
import shutil
from pathlib import Path

from kivy.clock import Clock


VIDEO_EXTENSIONS = {
    '.mp4', '.mkv', '.mov', '.avi', '.3gp', '.3g2', '.webm', '.m4v',
    '.mpeg', '.mpg', '.wmv', '.flv', '.ts', '.mts', '.m2ts', '.vob',
    '.ogv', '.asf', '.f4v'
}


class AndroidSafPicker:
    REQUEST_FILES = 7301
    REQUEST_FOLDER = 7302

    def __init__(self, callback, shared_uri_by_path=None):
        self.callback = callback
        self._activity = None
        self._request_code = None
        self._append = False
        self.uri_by_path = shared_uri_by_path if shared_uri_by_path is not None else {}
        self._seen_uris = {str(uri.toString()) for uri in self.uri_by_path.values()}
        self.duplicate_count = 0

    def open_files(self, append=False):
        self.duplicate_count = 0
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType('video/*')
        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, True)
        self._launch(intent, self.REQUEST_FILES, append)

    def open_folder(self, append=False):
        self.duplicate_count = 0
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
        self._launch(intent, self.REQUEST_FOLDER, append)

    def _launch(self, intent, request_code, append):
        from android import activity
        from jnius import autoclass
        self._activity = activity
        self._request_code = request_code
        self._append = bool(append)
        activity.bind(on_activity_result=self._on_activity_result)
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        PythonActivity.mActivity.startActivityForResult(intent, request_code)

    def _deliver(self, value):
        # Never touch Kivy widgets from Android's Java/activity callback thread.
        Clock.schedule_once(lambda _dt: self.callback(value, self._append), 0)

    def _on_activity_result(self, request_code, result_code, intent):
        if request_code != self._request_code:
            return
        try:
            self._activity.unbind(on_activity_result=self._on_activity_result)
        except Exception:
            pass
        if result_code != -1 or intent is None:
            return
        try:
            paths = (self._handle_files(intent)
                     if request_code == self.REQUEST_FILES
                     else self._handle_folder(intent))
            self._deliver(paths)
        except Exception as exc:
            self._deliver(exc)

    def _cache_dir(self):
        from kivy.app import App
        app = App.get_running_app()
        path = Path(app.user_data_dir) / 'vid_import'
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _take_permission(self, uri, flags):
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        grant_flags = flags & (
            Intent.FLAG_GRANT_READ_URI_PERMISSION |
            Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        )
        if grant_flags:
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            resolver = PythonActivity.mActivity.getContentResolver()
            try:
                resolver.takePersistableUriPermission(uri, grant_flags)
            except Exception:
                pass

    def _display_name(self, uri):
        from jnius import autoclass
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        OpenableColumns = autoclass('android.provider.OpenableColumns')
        resolver = PythonActivity.mActivity.getContentResolver()
        cursor = resolver.query(uri, [OpenableColumns.DISPLAY_NAME], None, None, None)
        if cursor is None:
            raise RuntimeError('فایل‌گردان گوشی نام فایل را برنگرداند.')
        try:
            if cursor.moveToFirst():
                index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if index >= 0:
                    return str(cursor.getString(index))
        finally:
            cursor.close()
        return 'video'

    def _copy_uri(self, uri, display_name):
        uri_key = str(uri.toString())
        if uri_key in self._seen_uris:
            self.duplicate_count += 1
            return None
        from jnius import autoclass
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        resolver = PythonActivity.mActivity.getContentResolver()
        safe_name = re.sub(
            r'[\\/:*?"<>|]+', '_', str(display_name)
        ).strip(' .') or 'video'
        if Path(safe_name).suffix.lower() not in VIDEO_EXTENSIONS:
            return None

        cache = self._cache_dir()
        destination = cache / safe_name
        if destination.exists():
            stem, ext = destination.stem, destination.suffix
            index = 1
            while destination.exists():
                destination = cache / f'{stem}-{index}{ext}'
                index += 1

        descriptor = resolver.openFileDescriptor(uri, 'r')
        if descriptor is None:
            raise RuntimeError(f'اندروید نتوانست فایل را باز کند: {safe_name}')
        try:
            fd = os.dup(int(descriptor.getFd()))
            with os.fdopen(fd, 'rb', closefd=True) as source, \
                    open(destination, 'wb') as target:
                shutil.copyfileobj(source, target, 1024 * 1024)
                target.flush()
                os.fsync(target.fileno())
        except Exception as exc:
            try:
                destination.unlink(missing_ok=True)
            except Exception:
                pass
            raise RuntimeError(
                f'خواندن فایل «{safe_name}» ناموفق بود: {type(exc).__name__}: {exc}'
            ) from exc
        finally:
            descriptor.close()

        self.uri_by_path[str(destination)] = uri
        self._seen_uris.add(uri_key)
        return str(destination)

    def rename_document(self, cached_path, new_name):
        """Rename the original Android document and keep its cache mapping."""
        from jnius import autoclass
        cached = Path(cached_path)
        uri = self.uri_by_path.get(str(cached))
        if uri is None:
            raise RuntimeError('دسترسی فایل اصلی موجود نیست؛ ویدیوها را دوباره انتخاب کن.')

        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        DocumentsContract = autoclass('android.provider.DocumentsContract')
        resolver = PythonActivity.mActivity.getContentResolver()
        renamed_uri = DocumentsContract.renameDocument(resolver, uri, str(new_name))
        if renamed_uri is None:
            raise RuntimeError('ارائه‌دهنده فایل گوشی امکان تغییر نام این فایل را نداد.')

        actual_name = self._display_name(renamed_uri)
        destination = cached.with_name(actual_name)
        if destination.exists() and destination != cached:
            stem, ext = destination.stem, destination.suffix
            index = 1
            while destination.exists():
                destination = cached.with_name(f'{stem}-{index}{ext}')
                index += 1

        cached.rename(destination)
        self.uri_by_path.pop(str(cached), None)
        self.uri_by_path[str(destination)] = renamed_uri
        return str(destination)

    def _handle_files(self, intent):
        from jnius import autoclass
        paths = []
        clip = intent.getClipData()
        if clip is not None:
            for index in range(clip.getItemCount()):
                uri = clip.getItemAt(index).getUri()
                if uri is None:
                    continue
                self._take_permission(uri, intent.getFlags())
                copied = self._copy_uri(uri, self._display_name(uri))
                if copied:
                    paths.append(copied)
        else:
            uri = intent.getData()
            if uri is not None:
                self._take_permission(uri, intent.getFlags())
                copied = self._copy_uri(uri, self._display_name(uri))
                if copied:
                    paths.append(copied)
        return paths

    def _handle_folder(self, intent):
        from jnius import autoclass
        uri = intent.getData()
        if uri is None:
            return []
        self._take_permission(uri, intent.getFlags())

        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        DocumentsContract = autoclass('android.provider.DocumentsContract')
        Document = autoclass('android.provider.DocumentsContract$Document')
        resolver = PythonActivity.mActivity.getContentResolver()

        tree_id = DocumentsContract.getTreeDocumentId(uri)
        children_uri = DocumentsContract.buildChildDocumentsUriUsingTree(uri, tree_id)
        projection = [
            Document.COLUMN_DOCUMENT_ID,
            Document.COLUMN_DISPLAY_NAME,
            Document.COLUMN_MIME_TYPE,
        ]
        cursor = resolver.query(children_uri, projection, None, None, None)
        paths = []
        if cursor is None:
            return paths

        try:
            id_col = cursor.getColumnIndex(Document.COLUMN_DOCUMENT_ID)
            name_col = cursor.getColumnIndex(Document.COLUMN_DISPLAY_NAME)
            mime_col = cursor.getColumnIndex(Document.COLUMN_MIME_TYPE)
            while cursor.moveToNext():
                name = str(cursor.getString(name_col)) if name_col >= 0 else 'video'
                mime = str(cursor.getString(mime_col)) if mime_col >= 0 else ''
                if mime and not mime.startswith('video/'):
                    continue
                if Path(name).suffix.lower() not in VIDEO_EXTENSIONS:
                    continue
                document_id = cursor.getString(id_col)
                child_uri = DocumentsContract.buildDocumentUriUsingTree(uri, document_id)
                copied = self._copy_uri(child_uri, name)
                if copied:
                    paths.append(copied)
        finally:
            cursor.close()
        return paths


def publish_to_shared_movies(source_path):
    """Publish output to Movies/FORE TOOLS/VID via MediaStore (Android 10+)."""
    import mimetypes
    from jnius import autoclass
    from android import api_version

    if int(api_version) < 29:
        raise RuntimeError(
            "ذخیره در پوشه مشترک برای اندرویدهای قدیمی‌تر از 10 پشتیبانی نمی‌شود."
        )

    source = Path(source_path)
    PythonActivity = autoclass('org.kivy.android.PythonActivity')
    MediaStore = autoclass('android.provider.MediaStore')
    ContentValues = autoclass('android.content.ContentValues')
    MediaColumns = autoclass('android.provider.MediaStore$MediaColumns')
    resolver = PythonActivity.mActivity.getContentResolver()

    # Pyjnius can select ContentValues.put(String, byte[]) for Python str
    # on some Android builds. Pass explicit Java String/Integer objects so
    # the String overload is selected reliably.
    JavaString = autoclass('java.lang.String')
    JavaInteger = autoclass('java.lang.Integer')
    values = ContentValues()
    values.put(JavaString(MediaColumns.DISPLAY_NAME), JavaString(source.name))
    values.put(JavaString(MediaColumns.MIME_TYPE), JavaString(
        mimetypes.guess_type(source.name)[0] or 'video/mp4'))
    values.put(JavaString(MediaColumns.RELATIVE_PATH), JavaString('Movies/FORE TOOLS/VID/'))
    values.put(JavaString(MediaColumns.IS_PENDING), JavaInteger(1))

    uri = resolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values)
    if uri is None:
        raise RuntimeError('اندروید نتوانست فایل خروجی را در حافظه مشترک ایجاد کند.')

    descriptor = None
    try:
        descriptor = resolver.openFileDescriptor(uri, 'w')
        if descriptor is None:
            raise RuntimeError('امکان نوشتن فایل خروجی در حافظه مشترک وجود ندارد.')
        fd = os.dup(int(descriptor.getFd()))
        with open(source, 'rb') as src, os.fdopen(fd, 'wb', closefd=True) as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        descriptor.close()
        descriptor = None

        ready = ContentValues()
        ready.put(JavaString(MediaColumns.IS_PENDING), JavaInteger(0))
        resolver.update(uri, ready, None, None)
        return str(uri.toString())
    except Exception:
        try:
            resolver.delete(uri, None, None)
        except Exception:
            pass
        raise
    finally:
        if descriptor is not None:
            try:
                descriptor.close()
            except Exception:
                pass
