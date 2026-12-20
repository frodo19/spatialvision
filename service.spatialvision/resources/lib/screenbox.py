"""Where the picture surface of each room is, in panel pixels (640 by 400), for the logo that stands on it:
(room, frame, "tall") -> (its left, its right, its top edge at the middle, how many degrees that edge goes down toward
the right). Measured on its screen.png (tools: the room_file() of each)."""

BOX = {
    ('classic', 'raised', False): (305, 496, 95.8, 3.2),
    ('classic', 'tight', False): (297.5, 505.5, 87.8, 3.28),
    ('classic', 'wide', False): (274, 481.5, 84, 1.73),
    ('classic', 'wide', True): (275.5, 476, 94.2, 1.61),
    ('high', 'raised', False): (310.5, 480.5, 97.8, 2.74),
    ('high', 'tight', False): (304.5, 487.5, 90.5, 2.74),
    ('high', 'wide', False): (283, 466.5, 87.8, 1.37),
    ('high', 'wide', True): (284.5, 462.5, 96.8, 1.41),
    ('listening', 'raised', False): (305, 496, 95.8, 3.2),
    ('listening', 'tight', False): (297.5, 505.5, 87.8, 3.28),
    ('listening', 'wide', False): (274, 481.5, 84, 1.73),
    ('listening', 'wide', True): (275.5, 476, 94.2, 1.61),
}
