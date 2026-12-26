def recommend_crop(reading):
    if reading is None:
        return (
            "Millet",
            "A resilient, drought-tolerant option while sensor data is unavailable.",
        )
    if reading.temperature >= 25 and reading.humidity >= 50:
        return (
            "Rice",
            "Warm, humid conditions are suitable; ensure sustainable water availability.",
        )
    if reading.temperature >= 20 and reading.humidity < 50:
        return (
            "Maize",
            "Warm conditions with moderate humidity favor maize; monitor soil moisture.",
        )
    return (
        "Wheat",
        "Current cooler conditions are generally compatible with wheat cultivation.",
    )
