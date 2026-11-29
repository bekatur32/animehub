from django.db import models
from django.contrib.auth.models import User

class Review(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    anime = models.ForeignKey('catalog.Anime', on_delete=models.CASCADE, related_name='reviews')
    title = models.CharField(max_length=200)
    body = models.TextField()
    score = models.PositiveSmallIntegerField()  # 1-10
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        unique_together = ('user', 'anime')  # один обзор на тайтл