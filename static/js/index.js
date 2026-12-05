/* Native navigation and media loading; no widget or jQuery dependencies. */
(function () {
  'use strict';

  function initialize() {
    document.querySelectorAll('.navbar-burger').forEach(function (burger) {
      var menu = document.getElementById(burger.getAttribute('aria-controls') || burger.getAttribute('data-target'));
      burger.addEventListener('click', function () {
        var expanded = burger.getAttribute('aria-expanded') !== 'true';
        burger.setAttribute('aria-expanded', String(expanded));
        burger.classList.toggle('is-active', expanded);
        if (menu) menu.classList.toggle('is-active', expanded);
      });
    });

    document.querySelectorAll('.uz-feature-carousel').forEach(function (carousel) {
      var count = carousel.querySelectorAll('.item').length;
      function move(step) {
        var width = carousel.getBoundingClientRect().width;
        if (!width || !count || !Number.isFinite(step)) return;
        var currentIndex = Math.round(carousel.scrollLeft / width);
        var nextIndex = ((currentIndex + step) % count + count) % count;
        carousel.scrollTo({ left: nextIndex * width, behavior: 'auto' });
      }
      document.querySelectorAll('[data-carousel]').forEach(function (button) {
        if (button.getAttribute('data-carousel') !== carousel.id) return;
        button.addEventListener('click', function () {
          move(Number(button.getAttribute('data-step')));
        });
      });
      carousel.addEventListener('keydown', function (event) {
        if (event.target === carousel && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
          event.preventDefault();
          move(event.key === 'ArrowLeft' ? -1 : 1);
        }
      });
    });

    document.querySelectorAll('.uz-video-facade[data-youtube]').forEach(function (facade) {
      var button = facade.querySelector('.uz-embed-play');
      if (!button) return;
      button.addEventListener('click', function () {
        var url = new URL(facade.getAttribute('data-youtube'), document.baseURI);
        url.searchParams.set('autoplay', '1');
        var iframe = document.createElement('iframe');
        iframe.src = url.href;
        iframe.title = 'UnrealZoo paper video';
        iframe.allow = 'autoplay; encrypted-media; picture-in-picture';
        iframe.allowFullscreen = true;
        facade.replaceChildren(iframe);
      }, { once: true });
    });

    var videos = Array.from(document.querySelectorAll('video'));
    var ambientVideos = Array.from(document.querySelectorAll('video[data-autoplay], video[autoplay]'));
    var ambient = new Set(ambientVideos);
    var visible = new Set();
    var pending = new WeakSet();
    var images = Array.from(document.querySelectorAll('img[data-src]'));

    function transfer(element, attribute) {
      var value = element.getAttribute('data-' + attribute);
      if (value === null) return false;
      element.setAttribute(attribute, value);
      element.removeAttribute('data-' + attribute);
      return true;
    }

    function loadPoster(video) {
      transfer(video, 'poster');
    }

    function loadVideo(video) {
      loadPoster(video);
      var changed = transfer(video, 'src');
      video.querySelectorAll('source[data-src]').forEach(function (source) {
        changed = transfer(source, 'src') || changed;
      });
      if (changed || video.error) video.load();
    }

    function loadImage(image) {
      // Select the modern picture source before assigning the fallback image.
      var picture = image.parentElement;
      if (picture && picture.tagName === 'PICTURE') {
        picture.querySelectorAll('source[data-srcset]').forEach(function (source) {
          transfer(source, 'srcset');
        });
      }
      transfer(image, 'srcset');
      transfer(image, 'src');
    }

    // Also used without IntersectionObserver. Account for scroll-snap clipping,
    // not just the viewport, so hidden carousel slides never count as visible.
    function visibleRatio(element) {
      var rect = element.getBoundingClientRect();
      var left = Math.max(0, rect.left);
      var top = Math.max(0, rect.top);
      var right = Math.min(window.innerWidth || document.documentElement.clientWidth, rect.right);
      var bottom = Math.min(window.innerHeight || document.documentElement.clientHeight, rect.bottom);
      for (var parent = element.parentElement; parent; parent = parent.parentElement) {
        var style = window.getComputedStyle(parent);
        var bounds = parent.getBoundingClientRect();
        if (/hidden|clip|scroll|auto/.test(style.overflowX)) {
          left = Math.max(left, bounds.left);
          right = Math.min(right, bounds.right);
        }
        if (/hidden|clip|scroll|auto/.test(style.overflowY)) {
          top = Math.max(top, bounds.top);
          bottom = Math.min(bottom, bounds.bottom);
        }
      }
      return rect.width && rect.height ? Math.max(0, right - left) * Math.max(0, bottom - top) / (rect.width * rect.height) : 0;
    }

    function playAmbient(video) {
      if (document.hidden || !visible.has(video) || visibleRatio(video) < 0.12) {
        video.pause();
        return;
      }
      if (pending.has(video) || !video.paused) return;
      video.muted = true;
      loadVideo(video);
      pending.add(video);
      var result;
      try {
        result = video.play();
      } catch (error) {
        pending.delete(video);
        return;
      }
      if (result && typeof result.then === 'function') {
        result.then(function () {
          pending.delete(video);
          if (document.hidden || !visible.has(video) || visibleRatio(video) < 0.12) video.pause();
        }, function () {
          // Autoplay can be denied; native controls remain usable.
          pending.delete(video);
        });
      } else {
        pending.delete(video);
      }
    }

    videos.forEach(function (video) {
      // Scheduling belongs exclusively to the visibility observer.
      video.autoplay = false;
      video.removeAttribute('autoplay');
      if (ambient.has(video)) return;
      var button = video.parentElement && video.parentElement.querySelector('.uz-preview-play');
      function restoreButton() {
        if (button) button.hidden = false;
      }
      function activate() {
        loadVideo(video);
        video.controls = true;
        try {
          var result = video.play();
          if (result && typeof result.catch === 'function') result.catch(restoreButton);
        } catch (error) {
          restoreButton();
        }
      }
      if (button) button.addEventListener('click', activate);
      video.addEventListener('playing', function () {
        if (button) button.hidden = true;
        if (document.hidden) video.pause();
      });
      video.addEventListener('error', restoreButton);
      // Hydrate before native-control interaction as well as the custom button.
      video.addEventListener('pointerdown', function () { loadVideo(video); });
      video.addEventListener('keydown', function (event) {
        if (event.key === ' ' || event.key === 'Enter') loadVideo(video);
      });
    });

    if ('IntersectionObserver' in window) {
      var nearObserver = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting || entry.intersectionRatio < 0.01) return;
          var target = entry.target;
          if (videos.indexOf(target) !== -1) {
            loadPoster(target);
            if (ambient.has(target)) loadVideo(target);
          } else {
            loadImage(target);
          }
          nearObserver.unobserve(target);
        });
      }, { rootMargin: '300px 0px', threshold: 0.01 });
      // No horizontal margin or scrollMargin: preserve overflow clipping so
      // only each gallery's active slide can start fetching its media.
      videos.concat(images).forEach(function (element) { nearObserver.observe(element); });

      var playbackObserver = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting && entry.intersectionRatio >= 0.12) {
            visible.add(entry.target);
            playAmbient(entry.target);
          } else {
            visible.delete(entry.target);
            entry.target.pause();
          }
        });
      }, { threshold: [0, 0.12] });
      ambientVideos.forEach(function (video) { playbackObserver.observe(video); });
    } else {
      // Older browsers still defer opt-in sources. Only visible ambient clips
      // hydrate; fallback scroll/resize checks include overflow ancestors.
      videos.forEach(loadPoster);
      images.forEach(loadImage);
      var scheduled = false;
      function updateFallback() {
        scheduled = false;
        ambientVideos.forEach(function (video) {
          if (visibleRatio(video) >= 0.12) visible.add(video);
          else visible.delete(video);
          playAmbient(video);
        });
      }
      function scheduleFallback() {
        if (scheduled) return;
        scheduled = true;
        window.requestAnimationFrame(updateFallback);
      }
      document.addEventListener('scroll', scheduleFallback, { capture: true, passive: true });
      window.addEventListener('resize', scheduleFallback, { passive: true });
      updateFallback();
    }

    document.addEventListener('visibilitychange', function () {
      if (document.hidden) {
        videos.forEach(function (video) { video.pause(); });
      } else {
        // User-activated previews are intentionally not restarted automatically.
        ambientVideos.forEach(function (video) {
          if (visibleRatio(video) >= 0.12) visible.add(video);
          else visible.delete(video);
          playAmbient(video);
        });
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize, { once: true });
  else initialize();
}());
