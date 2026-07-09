from django.db import models
from django.contrib.auth.models import User

class UserProfile(models.Model):
    ROLE_CHOICES = [('farmer', 'Farmer'), ('doctor', 'Doctor')]
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='farmer')
    phone = models.CharField(max_length=15, null=True, blank=True)
    location = models.CharField(max_length=100, null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} - {self.role}"

class Animal(models.Model):
    CATEGORY_CHOICES = [
        ('cow', 'Cow'), ('goat', 'Goat'), ('hen', 'Hen'), ('duck', 'Duck')
    ]
    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    tag_id = models.CharField(max_length=50, unique=True)
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)
    breed = models.CharField(max_length=100, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    last_vaccination_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.tag_id} - {self.category}"

class FeedStock(models.Model):
    """একবারে feed কেনার রেকর্ড"""
    FEED_TYPE_CHOICES = [
        ('grass', 'ঘাস/খড়'),
        ('concentrate', 'দানাদার খাদ্য'),
        ('bran', 'ভুসি/কুঁড়া'),
        ('fishmeal', 'মাছের খাবার'),
        ('poultry_feed', 'মুরগির খাবার'),
        ('other', 'অন্যান্য'),
    ]
    ANIMAL_TYPE_CHOICES = [
        ('cow',  'গরু'),
        ('goat', 'ছাগল'),
        ('hen',  'মুরগি'),
        ('duck', 'হাঁস'),
        ('all',  'সব প্রাণী'),
    ]
    farmer           = models.ForeignKey(User, on_delete=models.CASCADE)
    for_animal_type  = models.CharField(max_length=10, choices=ANIMAL_TYPE_CHOICES, default='all')  # নতুন field
    feed_type        = models.CharField(max_length=20, choices=FEED_TYPE_CHOICES, default='other')
    feed_name        = models.CharField(max_length=100)
    quantity_kg      = models.DecimalField(max_digits=8, decimal_places=2)
    price_per_kg     = models.DecimalField(max_digits=8, decimal_places=2)
    total_cost       = models.DecimalField(max_digits=10, decimal_places=2)
    remaining_kg     = models.DecimalField(max_digits=8, decimal_places=2)
    purchase_date    = models.DateField(auto_now_add=True)
    note             = models.CharField(max_length=200, null=True, blank=True)

    @property
    def used_kg(self):
        return float(self.quantity_kg - self.remaining_kg)

    @property
    def used_percent(self):
        if float(self.quantity_kg) == 0:
            return 0
        return round(float(self.used_kg) / float(self.quantity_kg) * 100)

    @property
    def cost_per_day_used(self):
        """প্রতি কেজি খরচ"""
        return float(self.price_per_kg)

    def __str__(self):
        return f"{self.feed_name} - {self.remaining_kg}kg বাকি"

class FeedUsage(models.Model):
    """প্রতিদিন কতটুকু feed দেওয়া হলো"""
    farmer    = models.ForeignKey(User, on_delete=models.CASCADE)
    feed_stock = models.ForeignKey(FeedStock, on_delete=models.CASCADE, related_name='usages')
    animal    = models.ForeignKey(Animal, on_delete=models.SET_NULL, null=True, blank=True)
    date      = models.DateField(auto_now_add=True)
    quantity_kg = models.DecimalField(max_digits=6, decimal_places=2)
    cost      = models.DecimalField(max_digits=8, decimal_places=2)   # auto-calculated

    def save(self, *args, **kwargs):
        # cost auto-calculate
        self.cost = float(self.quantity_kg) * float(self.feed_stock.price_per_kg)
        # stock থেকে বাদ দাও
        self.feed_stock.remaining_kg = float(self.feed_stock.remaining_kg) - float(self.quantity_kg)
        self.feed_stock.save()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} - {self.quantity_kg}kg"

class DailyFarmDiary(models.Model):
    farmer = models.ForeignKey(User, on_delete=models.CASCADE)
    animal = models.ForeignKey(Animal, on_delete=models.SET_NULL, null=True, blank=True)
    date   = models.DateField(auto_now_add=True)

    milk_income   = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    meat_income   = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    egg_income    = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)

    feed_cost     = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    medicine_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    other_cost    = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)

    @property
    def total_income(self):
        return float(self.milk_income + self.meat_income + self.egg_income)

    @property
    def total_expense(self):
        return float(self.feed_cost + self.medicine_cost + self.other_cost)

    @property
    def net_profit(self):
        return self.total_income - self.total_expense

class HealthConsultation(models.Model):
    farmer        = models.ForeignKey(User, on_delete=models.CASCADE)
    animal_reg_id = models.CharField(max_length=50)
    symptoms      = models.TextField()
    status        = models.CharField(max_length=20, default='Pending')
    date          = models.DateTimeField(auto_now_add=True)

class VaccinationRecord(models.Model):
    animal = models.ForeignKey(Animal, on_delete=models.CASCADE, related_name='vaccinations')
    date   = models.DateField()

    def __str__(self):
        return f"{self.animal.tag_id} - {self.date}"
