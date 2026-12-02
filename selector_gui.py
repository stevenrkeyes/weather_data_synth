import tkinter as tk

import numpy as np
from PIL import Image, ImageDraw, ImageTk

import weather_audio


def _crop_to_circle(x, y, center, bounding_radius):
    # get the polar coordinates
    theta = np.arctan2(y - center[1], x - center[0])
    r = np.sqrt((x - center[0]) ** 2 + (y - center[1]) ** 2)
    # check if it's outside the circle
    if r > bounding_radius:
        x = center[0] + bounding_radius * np.cos(theta)
        y = center[1] + bounding_radius * np.sin(theta)
    return (x, y)


def _x_y_to_lat_long(x, y, center, bounding_radius, center_longitude_degrees):
    lat = np.arcsin((center[1] - y) / bounding_radius)
    long = np.arcsin((x - center[0]) / (bounding_radius * np.cos(lat)))

    # convert to degrees
    lat = np.degrees(lat)
    long = np.degrees(long)

    # longitude is calculated from the center of the 2D projection of the globe; shift it by that location's longitude
    long = long + center_longitude_degrees
    # keep within +/-180 degrees
    long = (long + 180) % 360 - 180

    return (lat, long)


def run_gui():
    root_window = tk.Tk()
    root_window.title("Weather Data Synth")
    root_window.configure(bg="#C0C0C0")

    globe_image_full = Image.open("earth-32x32-40f-s-r.png")

    GLOBE_SIZE = 250
    ROTATION_STEP = 5

    rotation_index = 0

    globe_label = tk.Label(root_window)
    globe_label.pack()

    def set_globe_image(rotation_index, coords=None):
        column_index = (rotation_index % 20) * 32
        row_index = (rotation_index // 20) * 32
        globe_image_cropped = globe_image_full.crop((column_index, row_index, column_index + 32, row_index + 32))
        globe_image_resized = globe_image_cropped.resize((GLOBE_SIZE, GLOBE_SIZE), Image.Resampling.NEAREST)
        globe_image_overlay = ImageDraw.Draw(globe_image_resized)
        # Add a cursor if coords are provided
        if coords is not None:
            x, y = coords
            globe_image_overlay.line((x, 0, x, GLOBE_SIZE), fill="white", width=2)
            globe_image_overlay.line((0, y, GLOBE_SIZE, y), fill="white", width=2)
            BOX_WIDTH = 10
            HALF_WIDTH = BOX_WIDTH / 2
            globe_image_overlay.line(
                (x - HALF_WIDTH, y - HALF_WIDTH, x + HALF_WIDTH, y - HALF_WIDTH), fill="white", width=2
            )
            globe_image_overlay.line(
                (x - HALF_WIDTH, y + HALF_WIDTH, x + HALF_WIDTH, y + HALF_WIDTH), fill="white", width=2
            )
            globe_image_overlay.line(
                (x - HALF_WIDTH, y - HALF_WIDTH, x - HALF_WIDTH, y + HALF_WIDTH), fill="white", width=2
            )
            globe_image_overlay.line(
                (x + HALF_WIDTH, y - HALF_WIDTH, x + HALF_WIDTH, y + HALF_WIDTH), fill="white", width=2
            )
        globe_image = ImageTk.PhotoImage(globe_image_resized)
        globe_label.config(image=globe_image)
        # keep a reference to the image to prevent it from being garbage collected
        globe_label.image = globe_image

    set_globe_image(rotation_index)

    def click_globe(event):
        # draw lines on the click point
        x = event.x
        y = event.y

        # crop the coordinates to a circle with radius ACTUAL_RADIUS
        ACTUAL_RADIUS = int((15.0 / 16.0) * GLOBE_SIZE / 2)
        GLOBE_CENTER = (GLOBE_SIZE / 2, GLOBE_SIZE / 2)
        (x, y) = _crop_to_circle(x, y, GLOBE_CENTER, ACTUAL_RADIUS)

        set_globe_image(rotation_index, (x, y))

        # convert x, y to lat, long
        center_longitude_degrees = -105 + rotation_index * 360 / 40
        lat, long = _x_y_to_lat_long(x, y, GLOBE_CENTER, ACTUAL_RADIUS, center_longitude_degrees)

        weather_audio.set_waveforms(lat, long)

    # capture left clicks on the globe
    globe_label.bind("<Button-1>", click_globe)

    def rotate_globe(direction):
        nonlocal rotation_index
        if direction == "left":
            rotation_index = (rotation_index - ROTATION_STEP) % 40
        elif direction == "right":
            rotation_index = (rotation_index + ROTATION_STEP) % 40
        set_globe_image(rotation_index)

    def rotate_globe_left():
        rotate_globe("left")

    def rotate_globe_right():
        rotate_globe("right")

    buttons = tk.Frame(root_window)
    buttons.pack()

    button_image_left = ImageTk.PhotoImage(Image.open("button.png").resize((50, 50)))
    button_image_right = ImageTk.PhotoImage(Image.open("button.png").resize((50, 50)).transpose(Image.FLIP_LEFT_RIGHT))
    tk.Button(buttons, image=button_image_left, command=rotate_globe_left).pack(side=tk.LEFT)
    tk.Button(buttons, image=button_image_right, command=rotate_globe_right).pack(side=tk.RIGHT)

    root_window.mainloop()
