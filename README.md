# Weather App 

I have attached both Assessment 1 and Assessment 2 (which is basically an extension of Assessment 1).

---

### Full Disclosure
I am not a frontend/UI designer — so apologies for the simple design.  
For the implementation, I took some references from Google, ChatGPT, and online platforms.  

### Implemented Functionalities in Both Assessments 
- **Assessment 1 features**: live weather search by city/zip/GPS, current conditions, 5‑day forecast, geolocation support.
- **Assessment 2 extensions**: 
  - CRUD with database (Create/Read/Update/Delete records)
  - Data validation for location/date ranges
  - Persistent storage of queries and results
- **Add‑ons**:
  - YouTube video previews (embedded iframes) for locations
  - Safety Index indicator with advice
  - “Best time to travel” recommendation
  - Export options
  - My name badge + Info button with Product Manager Accelerator description

### How to run:
```bash
pip install -r requirements.txt
export OPENWEATHER_KEY=your_openweather_api_key
export YOUTUBE_API_KEY=your_youtube_api_key
python app.py
```