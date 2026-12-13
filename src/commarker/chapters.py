import logging
import math
import os
import pathlib
import subprocess
import sys
from importlib.resources import files

import cv2

logger = logging.getLogger('chapters')
logger.setLevel(logging.DEBUG)
logger.addHandler(logging.StreamHandler())

class GenerateChaptersException(BaseException):
    def __init__(self, *args: object) -> None:
        super().__init__(*args)

class Chapter:
    def __init__(self, start: float, title: str):
        self.start = start
        self.title = title


def generate(filename: str, channel: str, remove_backup_file=False, embed_chapters=False, debug=False):
    path = pathlib.Path(filename)
    parent = path.parent
    stem = path.stem

    log_file = path.with_suffix(".log")
    logger = logging.getLogger(stem)
    logger.setLevel(logging.DEBUG)
    # create file handler which logs even debug messages
    fh = logging.FileHandler(log_file)
    ch = logging.StreamHandler()
    logger.addHandler(fh)
    logger.addHandler(ch)

    logger.info(
        f"Start generating chapters for {path}, remove backup file = {remove_backup_file}, embed chapters = {embed_chapters}")

    if debug:
        os.makedirs("out/", exist_ok=True)

    chapters_file = pathlib.Path(parent).joinpath(
        stem).with_suffix(".ffmeta")
    edl_file = pathlib.Path(parent).joinpath(
        stem).with_suffix(".edl")

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise GenerateChaptersException("Error: Could not open the video file")

    width = round(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = round(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    video_length = frame_count/fps

    mask_file = files("commarker").joinpath("masks", f"{channel}.jpg")
    if mask_file.is_file() == False:
        raise GenerateChaptersException(f"{channel} not supported")

    mask = cv2.imread(str(mask_file), cv2.IMREAD_GRAYSCALE)
    if mask is None:
        raise GenerateChaptersException("failed to open mask file")

    mask = cv2.resize(mask, (width, height))

    _, mask = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)

    ret, frame = cap.read()

    h_bins = 50
    s_bins = 60
    hist_size = [h_bins, s_bins]

    # hue varies from 0 to 179, saturation from 0 to 255
    h_ranges = [0, 180]
    s_ranges = [0, 256]
    ranges = h_ranges + s_ranges  # concat lists

    # Use the 0-th and 1-st channels
    channels = [0, 1]

    ref_file = files("commarker").joinpath("references", f"{channel}.jpg")
    ref_logo = cv2.imread(str(ref_file), cv2.IMREAD_COLOR)
    if ref_logo is None:
        raise GenerateChaptersException("failed to open ref logo file")

    hsv_ref = cv2.cvtColor(ref_logo, cv2.COLOR_BGR2HSV)
    hist_ref = cv2.calcHist([hsv_ref], channels, None,
                            hist_size, ranges)
    cv2.normalize(hist_ref, hist_ref, alpha=1,
                  beta=0, norm_type=cv2.NORM_L1)

    chapters: list[Chapter] = []

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_pos = cap.get(cv2.CAP_PROP_POS_FRAMES)

        if frame_pos % fps != 0:
            continue

        ts_in_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
        ts_in_s = ts_in_ms / 1000
        ts = "{:02}:{:02}".format(math.trunc(
            ts_in_s/60), round(ts_in_s) % 60)

        masked = cv2.bitwise_and(frame, frame, mask=mask)

        match channel:
            case "TRANS TV HD":
                y1, y2, x1, x2 = 67, 97, 1535, 1770
            case "TRANS 7 HD":
                y1, y2, x1, x2 = 111, 170, 1500, 1725
            case _:
                raise GenerateChaptersException(f"{channel} not supported")

        masked = masked[y1:y2, x1:x2]

        diff = cv2.absdiff(masked, ref_logo)

        score = diff[mask[y1:y2, x1:x2] > 0].mean() / 255.0

        hsv_frame = cv2.cvtColor(masked, cv2.COLOR_BGR2HSV)

        hist_frame = cv2.calcHist([hsv_frame], channels, None,
                                  hist_size, ranges)

        cv2.normalize(hist_frame, hist_frame, alpha=1,
                      beta=0, norm_type=cv2.NORM_L1)

        comparison = cv2.compareHist(
            hist_ref, hist_frame, cv2.HISTCMP_CORREL)

        logger.info(
            f"timestamp={ts};frame={frame_pos};comparison={comparison};score={score}")

        is_cur_show = score < 0.05
        kind = "show" if is_cur_show else "ad"

        prev_chapter = chapters[len(chapters)-1] if len(chapters) > 0 else None

        if prev_chapter is None or prev_chapter.title != kind.capitalize():
            prev_chapter_start = prev_chapter.start if prev_chapter is not None else 0

            duration = ts_in_ms - prev_chapter_start
            if prev_chapter_start > 0 and duration < 60000:
                chapters.pop()
                logger.info(
                    f"timestamp={ts};frame={frame_pos};comparison={comparison};duration={duration};note=chapters pop")
                continue

            logger.debug(
                f"timestamp={ts};frame={frame_pos};comparison={comparison};chapters={len(chapters)};prevchapter={prev_chapter.title if prev_chapter is not None else "none"};note={kind} start")
            chapters.append(
                Chapter(start=0 if prev_chapter is None else round(ts_in_ms), title=kind.capitalize()))

            if debug:
                cv2.imwrite(
                    f"out/{frame_pos}-{kind}-start.jpg", frame)
                cv2.imwrite(
                    f"out/{frame_pos}-masked-{kind}-start.jpg", masked)

            logger.info(
                f"timestamp={ts};frame={frame_pos};comparison={comparison};score={score};chapters={len(chapters)};note=add {kind} chapter")

    cap.release()

    with open(chapters_file, "w") as f:
        f.write(';FFMETADATA1\n')
        prev_chapter = None
        for chapter in chapters:
            if prev_chapter is not None and prev_chapter.title == chapter.title:
                continue

            f.write(
                f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={chapter.start}\ntitle={chapter.title}\n\n")

            prev_chapter = chapter

    with open(edl_file, "w") as f:
        for i, chapter in enumerate(chapters):
            if chapter.title == "Show":
                continue

            ad_start = chapter.start/1000.0
            next_chapter = (chapters[i +
                                     1].start if len(chapters) > i else video_length) / 1000.0

            f.write(f"{ad_start:.2f} {next_chapter:.2f} 0\n")

    if embed_chapters:
        logger.info("embedding chapters to video")
        backup_path = path.with_suffix(".bak")
        logger.info(f"backing up file {path} to {backup_path}")
        os.rename(path, backup_path)
        logger.info(f"adding chapters to {path}")
        subprocess.run(["ffmpeg", "-i", backup_path, "-i", chapters_file,
                        "-map", "0", "-map_metadata", "1", "-map_chapters", "1", "-c", "copy", path], check=True, stdout=sys.stdout)

        if remove_backup_file:
            logger.info(f"removing backup file on {backup_path}")
            os.remove(backup_path)
