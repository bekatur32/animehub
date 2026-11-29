# apps/catalog/models.py
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.utils.text import slugify


# ---------- Справочники ----------

class Genre(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Жанр'
        verbose_name_plural = 'Жанры'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=True)
        super().save(*args, **kwargs)


class Studio(models.Model):
    name = models.CharField(max_length=200, unique=True)
    slug = models.SlugField(max_length=220, unique=True, blank=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Студия'
        verbose_name_plural = 'Студии'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=False)
        super().save(*args, **kwargs)


# ---------- Аниме ----------

# Белый список доменов для video_url — иначе AdSense банит
ALLOWED_VIDEO_HOSTS = r'(kodik|sibnet|vk\.com|youtube\.com|youtu\.be|crunchyroll)\.'
video_url_validator = RegexValidator(
    regex=rf'^https?://([a-z0-9-]+\.)*({ALLOWED_VIDEO_HOSTS})',
    message='Разрешены только легальные источники: Kodik, Sibnet, VK, YouTube, Crunchyroll.',
)


class Anime(models.Model):
    class Type(models.TextChoices):
        TV      = 'tv', 'TV'
        MOVIE   = 'movie', 'Movie'
        OVA     = 'ova', 'OVA'
        ONA     = 'ona', 'ONA'
        SPECIAL = 'special', 'Special'

    class Status(models.TextChoices):
        ONGOING   = 'ongoing', 'Ongoing'
        FINISHED  = 'finished', 'Finished'
        ANNOUNCED = 'announced', 'Announced'

    class Season(models.TextChoices):
        WINTER = 'winter', 'Winter'
        SPRING = 'spring', 'Spring'
        SUMMER = 'summer', 'Summer'
        FALL   = 'fall', 'Fall'

    class AgeRating(models.TextChoices):
        G     = 'g', 'G'
        PG    = 'pg', 'PG'
        PG13  = 'pg13', 'PG-13'
        R17   = 'r17', 'R-17'
        R     = 'r', 'R+'

    # --- идентификация / SEO ---
    title       = models.CharField(max_length=300, db_index=True)
    title_en    = models.CharField(max_length=300, blank=True, db_index=True)
    title_jp    = models.CharField(max_length=300, blank=True)
    slug        = models.SlugField(max_length=320, unique=True)

    synopsis         = models.TextField(blank=True)
    meta_title       = models.CharField(max_length=70, blank=True)
    meta_description = models.CharField(max_length=160, blank=True)

    # --- классификация ---
    type       = models.CharField(max_length=10, choices=Type.choices, db_index=True)
    status     = models.CharField(max_length=12, choices=Status.choices, db_index=True)
    year       = models.PositiveSmallIntegerField(
        null=True, blank=True, db_index=True,
        validators=[MinValueValidator(1900), MaxValueValidator(2100)],
    )
    season     = models.CharField(max_length=10, choices=Season.choices, blank=True, db_index=True)
    age_rating = models.CharField(max_length=10, choices=AgeRating.choices, blank=True)
    duration   = models.PositiveIntegerField(null=True, blank=True, help_text='Минуты на эпизод')

    # --- денормализация (синхронизируется сигналами) ---
    episodes_count = models.PositiveIntegerField(default=0)
    rating_avg     = models.DecimalField(
        max_digits=4, decimal_places=2, default=0,
        validators=[MinValueValidator(0), MaxValueValidator(10)],
    )
    votes_count    = models.PositiveIntegerField(default=0)
    views_count    = models.PositiveIntegerField(default=0, editable=False)

    # --- медиа ---
    poster      = models.ImageField(upload_to='posters/', blank=True)
    banner      = models.ImageField(upload_to='banners/', blank=True)
    trailer_url = models.URLField(blank=True)

    # --- связи ---
    genres  = models.ManyToManyField(Genre,  related_name='animes', blank=True)
    studios = models.ManyToManyField(Studio, related_name='animes', blank=True)

    # --- импорт ---
    source       = models.CharField(max_length=20, blank=True, db_index=True)  # 'mal', 'anilist', 'shikimori'
    source_id    = models.CharField(max_length=64, blank=True, db_index=True)
    is_published = models.BooleanField(default=False, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-rating_avg', '-created_at']
        indexes = [
            models.Index(fields=['status', 'type']),
            models.Index(fields=['year', 'season']),
            models.Index(fields=['-rating_avg']),
            models.Index(fields=['-views_count']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['source', 'source_id'],
                condition=~models.Q(source_id=''),
                name='uniq_source_id_when_not_empty',
            ),
        ]
        verbose_name = 'Аниме'
        verbose_name_plural = 'Аниме'

    def __str__(self):
        return f'{self.title} ({self.year or "—"})'

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title_en or self.title) or 'anime'
            slug, i = base, 2
            while Anime.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base}-{i}'; i += 1
            self.slug = slug
        super().save(*args, **kwargs)


# ---------- Эпизоды ----------

class Episode(models.Model):
    anime = models.ForeignKey(Anime, on_delete=models.CASCADE, related_name='episodes')
    number = models.DecimalField(
        max_digits=6, decimal_places=1,
        help_text='Поддерживает спешлы: 1.5, 6.5 и т.п.',
    )
    title = models.CharField(max_length=300, blank=True)
    duration = models.PositiveIntegerField(null=True, blank=True, help_text='Секунды')
    video_url = models.URLField(blank=True, validators=[video_url_validator])
    player_type = models.CharField(max_length=30, blank=True, help_text='kodik / sibnet / own')
    thumbnail = models.ImageField(upload_to='episodes/', blank=True)
    is_filler = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True)
    aired_at = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['anime', 'number']
        constraints = [
            models.UniqueConstraint(fields=['anime', 'number'], name='uniq_ep_per_anime'),
        ]
        verbose_name = 'Эпизод'
        verbose_name_plural = 'Эпизоды'

    def __str__(self):
        return f'{self.anime.title} — эп. {self.number}'


# ---------- Вотчлист ----------

class Watchlist(models.Model):
    class Status(models.TextChoices):
        PLANNED   = 'planned', 'Запланировано'
        WATCHING  = 'watching', 'Смотрю'
        COMPLETED = 'completed', 'Просмотрено'
        ON_HOLD   = 'on_hold', 'Отложено'
        DROPPED   = 'dropped', 'Брошено'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='watchlist')
    anime = models.ForeignKey(Anime, on_delete=models.CASCADE, related_name='watchlist_entries')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    score = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
    )
    episodes_watched = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'anime')
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['anime', 'status']),
        ]
        verbose_name = 'Запись вотчлиста'
        verbose_name_plural = 'Вотчлисты'

    def __str__(self):
        return f'{self.user} → {self.anime} [{self.status}]'