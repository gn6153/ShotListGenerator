"""Windows 내장 OCR(로컬, 네트워크 없음)로 이미지 한 장의 글자를 읽는다."""
import numpy as np


class OcrUnavailable(RuntimeError):
    pass


class Reader:
    def __init__(self):
        from winrt.windows.media.ocr import OcrEngine

        self.engine = OcrEngine.try_create_from_user_profile_languages()
        if self.engine is None:
            raise OcrUnavailable("Windows OCR 언어 팩이 없어 컷 번호를 읽을 수 없습니다")

    def text(self, gray: np.ndarray) -> str:
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter

        gray = np.ascontiguousarray(gray, dtype=np.uint8)
        height, width = gray.shape
        writer = DataWriter()
        writer.write_bytes(np.dstack([gray, gray, gray, np.full_like(gray, 255)]).tobytes())
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(), BitmapPixelFormat.BGRA8, width, height)
        return self.engine.recognize_async(bitmap).get().text
