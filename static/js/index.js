window.HELP_IMPROVE_VIDEOJS = false;

var INTERP_BASE = "./static/interpolation/stacked";
var NUM_INTERP_FRAMES = 240;

var interp_images = [];
function preloadInterpolationImages() {
  for (var i = 0; i < NUM_INTERP_FRAMES; i++) {
    var path = INTERP_BASE + '/' + String(i).padStart(6, '0') + '.jpg';
    interp_images[i] = new Image();
    interp_images[i].src = path;
  }
}

function setInterpolationImage(i) {
  var image = interp_images[i];
  image.ondragstart = function() { return false; };
  image.oncontextmenu = function() { return false; };
  $('#interpolation-image-wrapper').empty().append(image);
}


$(document).ready(function() {
    // Check for click events on the navbar burger icon
    $(".navbar-burger").click(function() {
      // Toggle the "is-active" class on both the "navbar-burger" and the "navbar-menu"
      $(".navbar-burger").toggleClass("is-active");
      $(".navbar-menu").toggleClass("is-active");
      $(".navbar-burger").attr('aria-expanded', $(".navbar-menu").hasClass("is-active") ? 'true' : 'false');

    });

    // Native scroll-snap galleries use the same media frame as the other cards.
    document.querySelectorAll('.uz-feature-carousel').forEach(function(carousel) {
      var count = carousel.querySelectorAll('.item').length;
      function move(step) {
        var width = carousel.getBoundingClientRect().width;
        var currentIndex = Math.round(carousel.scrollLeft / width);
        var nextIndex = (currentIndex + step + count) % count;
        carousel.scrollTo({left: nextIndex * width, behavior: 'auto'});
      }
      document.querySelectorAll('[data-carousel="' + carousel.id + '"]').forEach(function(button) {
        button.addEventListener('click', function() { move(Number(button.getAttribute('data-step'))); });
      });
      carousel.addEventListener('keydown', function(event) {
        if (event.target === carousel && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
          event.preventDefault();
          move(event.key === 'ArrowLeft' ? -1 : 1);
        }
      });
    });

    // Keep offscreen carousels from downloading/decoding alongside the task GIFs.
    var ambientVideos = document.querySelectorAll('video[data-autoplay], video[autoplay]');
    if ('IntersectionObserver' in window) {
      var mediaObserver = new IntersectionObserver(function(entries) {
        entries.forEach(function(entry) {
          var video = entry.target;
          if (entry.isIntersecting && !document.hidden) {
            video.play().catch(function() { /* Native controls remain available. */ });
          } else {
            video.pause();
          }
        });
      }, { threshold: 0.12 });
      ambientVideos.forEach(function(video) { mediaObserver.observe(video); });
      document.addEventListener('visibilitychange', function() {
        if (document.hidden) {
          ambientVideos.forEach(function(video) { video.pause(); });
        } else {
          ambientVideos.forEach(function(video) {
            mediaObserver.unobserve(video);
            mediaObserver.observe(video);
          });
        }
      });
    }

    /*var player = document.getElementById('interpolation-video');
    player.addEventListener('loadedmetadata', function() {
      $('#interpolation-slider').on('input', function(event) {
        console.log(this.value, player.duration);
        player.currentTime = player.duration / 100 * this.value;
      })
    }, false);*/
    // This template widget is absent on the project page; do not fetch 240 missing frames.
    if (document.getElementById('interpolation-image-wrapper') &&
        document.getElementById('interpolation-slider')) {
      preloadInterpolationImages();
      $('#interpolation-slider').on('input', function(event) {
        setInterpolationImage(this.value);
      });
      setInterpolationImage(0);
      $('#interpolation-slider').prop('max', NUM_INTERP_FRAMES - 1);
    }

    bulmaSlider.attach();

})
