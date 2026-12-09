"""Unit tests for ImageBox: a rectangle in the image analysed."""

import numpy as np
import pytest

from reachy_alive.perception.vision.vision_measurements import CameraInfo, ImageBox

CAMERA = CameraInfo(width_px=320, height_px=180, focal_px=140.0)


def test_the_whole_image_starts_at_the_corner_and_spans_it():
    assert ImageBox.whole(CAMERA) == ImageBox(0.0, 0.0, 320.0, 180.0)


def test_a_square_is_centred_on_its_point():
    assert ImageBox.square_around(160, 90, 40, CAMERA) == ImageBox(140.0, 70.0, 40.0, 40.0)


def test_a_square_past_an_edge_moves_back_inside_the_image():
    assert ImageBox.square_around(5, 175, 40, CAMERA) == ImageBox(0.0, 140.0, 40.0, 40.0)


def test_a_cut_is_taken_from_the_whole_image_and_shrunk_to_about_the_target():
    # The camera's image is 4 times as wide as the image analysed, each pixel its column.
    image = np.tile(np.arange(1280), (720, 1))[:, :, None]
    box = ImageBox(100.0, 40.0, 56.0, 56.0)  # 224 camera pixels wide

    crop, scale = box.cut(image, step=4, target_px=112)

    assert crop.shape[:2] == (112, 112)  # one camera pixel in 2
    assert crop[0, 0, 0] == 400  # the box's left edge, in camera pixels
    assert scale == pytest.approx(0.5)  # a crop pixel is half a pixel of the image analysed


def test_a_point_of_the_crop_goes_back_to_the_image_analysed():
    box = ImageBox(100.0, 40.0, 56.0, 56.0)

    assert box.crop_to_image((60.0, 50.0), scale=0.5) == (130.0, 65.0)
